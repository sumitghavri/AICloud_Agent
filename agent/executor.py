import boto3
import time
import os
import traceback
import ipaddress
from botocore.exceptions import ClientError   # ← ADD THIS LINE


AMI_MAP = {
    "ubuntu": {
        "ap-south-1":    "ami-0f58b397bc5c1f2e8",
        "us-east-1":     "ami-0c7217cdde317cfec",
        "us-west-2":     "ami-03c983f9003cb9cd1",
        "eu-west-1":     "ami-0905a3c97561e0b69",
        "ap-southeast-1":"ami-0fa377108253bf620",
    },
    "amazon-linux": {
        "ap-south-1":    "ami-0f5ee92e2d63afc18",
        "us-east-1":     "ami-0c101f26f147fa7fd",
        "us-west-2":     "ami-0eb9f45f1e91e8ece",
        "eu-west-1":     "ami-0b9fd8b55a6e3c9d5",
        "ap-southeast-1":"ami-04c913012f8977029",
    },
    "amazon-linux-2": {   # alias
        "ap-south-1":    "ami-0f5ee92e2d63afc18",
        "us-east-1":     "ami-0c101f26f147fa7fd",
        "us-west-2":     "ami-0eb9f45f1e91e8ece",
        "eu-west-1":     "ami-0b9fd8b55a6e3c9d5",
        "ap-southeast-1":"ami-04c913012f8977029",
    },
    "debian": {
        "ap-south-1":    "ami-0376129347a538951",
        "us-east-1":     "ami-064519b8c76274859",
        "us-west-2":     "ami-0d53d72369335a9d6",
        "eu-west-1":     "ami-0905a3c97561e0b69",
        "ap-southeast-1":"ami-0fa377108253bf620",
    },
    "windows": {
        "ap-south-1":    "ami-0aef57767f5404a3c",
        "us-east-1":     "ami-0f9c44e98edf38a2b",
        "us-west-2":     "ami-0a2363a9cff180a64",
        "eu-west-1":     "ami-0b9d2c77e3d5db9f8",
        "ap-southeast-1":"ami-0abcdef1234567890",
    },
}

# Normalize user-typed OS strings to AMI_MAP keys
OS_ALIASES = {
    "amazon linux":   "amazon-linux",
    "amazonlinux":    "amazon-linux",
    "amazon linux 2": "amazon-linux-2",
    "al2":            "amazon-linux-2",
    "win":            "windows",
    "win server":     "windows",
    "windows server": "windows",
    "deb":            "debian",
    "ubuntu 22":      "ubuntu",
    "ubuntu 20":      "ubuntu",
}

DEFAULT_AMI = AMI_MAP["ubuntu"]["ap-south-1"]

SSM_PATHS = {
    "ubuntu": "/aws/service/canonical/ubuntu/server/22.04/1.0/lf/amd64/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-latest",
    "amazon-linux": "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64",
    "amazon-linux-2": "/aws/service/ami-amazon-linux-latest/amzn2-ami-hvm-x86_64-gp2",
    "debian": "/aws/service/debian/release/12/latest/amd64",
    "windows": "/aws/service/ami-windows-latest/Windows_Server-2022-English-Full-Base",
}

def get_ami(os_type: str, region: str, aws_creds: dict) -> str:
    raw    = (os_type or "ubuntu").lower().strip()
    os_key = OS_ALIASES.get(raw, raw.replace(" ", "-"))
    if os_key not in SSM_PATHS and os_key not in AMI_MAP:
        os_key = "ubuntu"
        
    # Attempt to dynamically fetch the latest valid AMI ID from SSM
    try:
        ssm = boto3.client(
            "ssm",
            region_name=region,
            aws_access_key_id=aws_creds.get("access_key"),
            aws_secret_access_key=aws_creds.get("secret_key")
        )
        response = ssm.get_parameter(Name=SSM_PATHS[os_key])
        return response["Parameter"]["Value"]
    except Exception:
        # Fallback to hardcoded map if dynamic fetch fails (e.g., missing IAM permissions for SSM)
        return AMI_MAP.get(os_key, AMI_MAP["ubuntu"]).get(region, DEFAULT_AMI)

def build_security_group_rules(ports: list) -> list:
    """Generate inbound rules from port list."""
    ports = ports or [22, 80]
    rules = []
    for port in ports:
        rules.append({
            "IpProtocol": "tcp",
            "FromPort": port,
            "ToPort": port,
            "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": f"Auto-opened port {port}"}],
        })
    return rules


def _deploy_single_ec2(params: dict, aws_creds: dict, index: int = 1, total: int = 1) -> dict:
    region        = params.get("region") or aws_creds.get("region") or "ap-south-1"
    instance_type = params.get("instance_type") or "t2.micro"
    os_type       = params.get("os") or "ubuntu"
    name_tag      = params.get("name_tag") or f"AICloudAgent-{index}"
    ports         = params.get("ports") or [22, 80]
    key_pair_name = params.get("key_pair")

    try:
        ec2 = boto3.client(
            "ec2",
            region_name=region,
            aws_access_key_id=aws_creds.get("access_key"),
            aws_secret_access_key=aws_creds.get("secret_key"),
        )

        # 1. Create a dedicated Security Group
        sg_name = f"aicloud-{name_tag}-sg"
        try:
            sg = ec2.create_security_group(
                GroupName=sg_name,
                Description=f"Auto-created by AI Cloud Agent for {name_tag}",
            )
            sg_id = sg["GroupId"]
            ec2.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=build_security_group_rules(ports),
            )
        except ClientError as e:           # ← was ec2.exceptions.ClientError
            if "InvalidGroup.Duplicate" in str(e):
                existing = ec2.describe_security_groups(GroupNames=[sg_name])
                sg_id = existing["SecurityGroups"][0]["GroupId"]
            else:
                raise e

        # 1.5 Auto-generate SSH KeyPair if needed
        # We make the key name region-specific because AWS KeyPairs are per-region.
        if not key_pair_name:
            key_pair_name = f"aicloud-key-{region}"
        
        pem_path = os.path.join(os.getcwd(), f"{key_pair_name}.pem")
        
        # Proactively check if the key exists in THIS region
        try:
            ec2.describe_key_pairs(KeyNames=[key_pair_name])
            # Key exists in AWS. If we don't have the local file, we won't be able to SSH,
            # but the launch will still succeed.
        except ClientError as e:
            if "InvalidKeyPair.NotFound" in str(e):
                # Key doesn't exist in this region, create it
                try:
                    key = ec2.create_key_pair(KeyName=key_pair_name)
                    with open(pem_path, "w") as f:
                        f.write(key["KeyMaterial"])
                    try:
                        os.chmod(pem_path, 0o400)
                    except:
                        pass # Windows compatibility
                except ClientError as ce:
                    if "InvalidKeyPair.Duplicate" not in str(ce):
                        raise ce
            else:
                raise e

        # 2. Build launch kwargs
        ami_id = get_ami(os_type, region, aws_creds)
        tags = [
            {"Key": "Name",         "Value": name_tag},
            {"Key": "CreatedBy",    "Value": "AICloudAgent"},
        ]
        if params.get("auto_teardown"):
            tags.append({"Key": "AutoTeardown", "Value": "24h"})
            
        launch_kwargs = {
            "ImageId":        ami_id,
            "InstanceType":   instance_type,
            "MinCount":       1,
            "MaxCount":       1,
            "SecurityGroupIds": [sg_id],
            "TagSpecifications": [{
                "ResourceType": "instance",
                "Tags": tags,
            }],
        }
        if key_pair_name:
            launch_kwargs["KeyName"] = key_pair_name

        # 3. Launch the instance
        response = ec2.run_instances(**launch_kwargs)
        instance = response["Instances"][0]
        instance_id = instance["InstanceId"]

        # 4. Wait for running
        waiter = ec2.get_waiter("instance_running")
        waiter.wait(InstanceIds=[instance_id], WaiterConfig={"Delay": 5, "MaxAttempts": 24})

        # 5. Get public IP
        desc = ec2.describe_instances(InstanceIds=[instance_id])
        public_ip = desc["Reservations"][0]["Instances"][0].get("PublicIpAddress", "N/A")

        # 6. Optional: Post-Install Commands via Paramiko
        ssh_output = ""
        cmds = params.get("post_install_commands")
        if cmds and public_ip != "N/A" and pem_path and os.path.exists(pem_path):
            try:
                import paramiko
                ssh = paramiko.SSHClient()
                ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                
                # Determine SSH user
                ssh_user = "ubuntu"
                if "amazon" in os_type.lower() or "linux" in os_type.lower(): ssh_user = "ec2-user"
                elif "debian" in os_type.lower(): ssh_user = "admin"
                
                # Poll for up to 60s
                success = False
                for _ in range(12):
                    try:
                        ssh.connect(hostname=public_ip, username=ssh_user, key_filename=pem_path, timeout=5)
                        success = True
                        break
                    except Exception:
                        time.sleep(5)
                        
                if success:
                    run_list = cmds if isinstance(cmds, list) else [cmds]
                    ssh_output += "\n\n**Post-Install Automations:**\n```bash\n"
                    # wait a little explicitly since apt-get locks can exist immediately after boot
                    time.sleep(5) 
                    for cmd in run_list:
                        stdin, stdout, stderr = ssh.exec_command(cmd)
                        out = stdout.read().decode('utf-8').strip()
                        err = stderr.read().decode('utf-8').strip()
                        ssh_output += f"$ {cmd}\n"
                        if out: ssh_output += f"{out}\n"
                        if err: ssh_output += f"{err}\n"
                    ssh_output += "```\n"
                    ssh.close()
                else:
                    ssh_output = "\n*(SSH connection timeout. Please run manually.)*"
            except Exception as e:
                ssh_output = f"\n*(SSH execution error: {str(e)})*"

        return {
            "success":     True,
            "instance_id": instance_id,
            "public_ip":   public_ip,
            "name_tag":    name_tag,
            "os":          os_type,
            "instance_type": instance_type,  
            "ports":       ports,
            "ssh_log":     ssh_output,
        }

    except Exception:
        return {
            "success":  False,
            "name_tag": name_tag,
            "error":    traceback.format_exc(),
        }


def deploy_ec2(params: dict, aws_creds: dict) -> dict:
    """
    Executes EC2 deployment(s).
    - If params['servers'] is a populated list: each server gets its OWN config
    - If not: all instances clone the base params
    """
    servers = params.get("servers")
    count   = int(params.get("count") or (len(servers) if servers else 1))
    region  = params.get("region") or aws_creds.get("region") or "ap-south-1"

    results = []
    for i in range(count):
        # Pick per-server config if available, else fall back to base params
        if servers and isinstance(servers, list) and i < len(servers):
            server_params = dict(servers[i])
            # Inherit region and key_pair from base if not set per-server
            server_params.setdefault("region",   region)
            server_params.setdefault("key_pair", params.get("key_pair"))
            server_params.setdefault("ports",    params.get("ports") or [22, 80])
        else:
            server_params = dict(params)

        results.append(_deploy_single_ec2(server_params, aws_creds, index=i+1, total=count))

    successes = [r for r in results if r["success"]]
    failures  = [r for r in results if not r["success"]]
    lines     = []

    if successes:
        lines.append(f"✅ **{len(successes)}/{count} EC2 Instance(s) Deployed Successfully!**\n")
        lines.append("| # | Name | Instance ID | Public IP | OS | Type | SSH |")
        lines.append("|---|---|---|---|---|---|---|")
        for idx, r in enumerate(successes, 1):
            ssh_user = "ubuntu"
            if "amazon" in r.get("os", "ubuntu").lower() or "linux" in r.get("os", "ubuntu").lower(): ssh_user = "ec2-user"
            ssh = f"`ssh -i aicloud-agent-key.pem {ssh_user}@{r['public_ip']}`" if r["public_ip"] != "N/A" else "N/A"
            lines.append(
                f"| {idx} | `{r['name_tag']}` | `{r['instance_id']}` | `{r['public_ip']}` "
                f"| `{r.get('os','ubuntu')}` | `{r.get('instance_type','t2.micro')}` | {ssh} |"
            )
            
        for r in successes:
            if r.get("ssh_log"):
                lines.append(f"\n**[ {r['name_tag']} ]** {r['ssh_log']}")

        if params.get("auto_teardown"):
            lines.append("⏰ **All instances securely tagged for auto-teardown in 24 hours.**")

    if failures:
        lines.append(f"\n❌ **{len(failures)} instance(s) failed:**")
        for r in failures:
            lines.append(f"\n**{r['name_tag']}**\n```\n{r['error']}\n```")

    return {
        "success": len(successes) > 0,
        "message": "\n".join(lines),
    }


def deploy_s3(params: dict, aws_creds: dict):
    """
    params: {
        'bucket_name': str,
        'region': str,
        'public_access': bool,
        'versioning': bool
    }
    """
    region = params.get("region", "ap-south-1")
    bucket = params["bucket_name"].lower()
    
    try:
        s3 = boto3.client(
            's3', 
            region_name=region,
            aws_access_key_id=aws_creds.get("access_key"),
            aws_secret_access_key=aws_creds.get("secret_key")
        )
        
        # Create bucket (us-east-1 does not tolerate LocationConstraint)
        if region == "us-east-1":
            s3.create_bucket(Bucket=bucket)
        else:
            s3.create_bucket(
                Bucket=bucket,
                CreateBucketConfiguration={'LocationConstraint': region}
            )
            
        # Configure Public Access Block
        if params.get("public_access"):
            s3.put_public_access_block(
                Bucket=bucket,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': False,
                    'IgnorePublicAcls': False,
                    'BlockPublicPolicy': False,
                    'RestrictPublicBuckets': False
                }
            )
        else:
            s3.put_public_access_block(
                Bucket=bucket,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': True,
                    'IgnorePublicAcls': True,
                    'BlockPublicPolicy': True,
                    'RestrictPublicBuckets': True
                }
            )
            
        # Configure Versioning
        if params.get("versioning"):
            s3.put_bucket_versioning(
                Bucket=bucket,
                VersioningConfiguration={'Status': 'Enabled'}
            )
            
        return {"status": "success", "message": f"✅ **Successfully created S3 Bucket!**\n\n**Bucket Name:** `{bucket}`\n**Region:** `{region}`\n**Public Access:** `{'Enabled' if params.get('public_access') else 'Blocked'}`\n**Versioning:** `{'Enabled' if params.get('versioning') else 'Disabled'}`"}
        
    except ClientError as e:
        return {"status": "error", "message": f"❌ S3 Deployment Failed:\n\n```text\n{str(e)}\n```"}


def destroy_aws_resource(params: dict, aws_creds: dict):
    identifier = params.get("resource_identifier", "")
    region = params.get("region") or aws_creds.get("region", "ap-south-1")
    
    ec2 = boto3.client(
        "ec2",
        region_name=region,
        aws_access_key_id=aws_creds.get("access_key"),
        aws_secret_access_key=aws_creds.get("secret_key"),
    )
    
    def _get_instances_for_id(ec2_client, id_val: str):
        id_val = id_val.strip().lower()
        if id_val == "all":
            resp = ec2_client.describe_instances(
                Filters=[{"Name": "tag:CreatedBy", "Values": ["AICloudAgent"]}]
            )
        elif id_val.startswith("i-"):
            resp = ec2_client.describe_instances(InstanceIds=[id_val])
        else:
            resp = ec2_client.describe_instances(
                Filters=[{"Name": "tag:Name", "Values": [id_val]}]
            )
        result = []
        for r in resp.get("Reservations", []):
            for i in r.get("Instances", []):
                if i.get("State", {}).get("Name") not in ["terminated", "shutting-down"]:
                    result.append(i["InstanceId"])
        return result
    
    try:
        to_terminate = []
        if isinstance(identifier, list):
            for item in identifier:
                to_terminate.extend(_get_instances_for_id(ec2, item))
        else:
            to_terminate.extend(_get_instances_for_id(ec2, str(identifier)))
        
        # Deduplicate
        to_terminate = list(set(to_terminate))
                    
        if not to_terminate:
            return {"status": "success", "message": f"🤷 Could not find any active agent-deployed instances matching `{identifier}`. They may already be terminated."}
            
        ec2.terminate_instances(InstanceIds=to_terminate)
        
        md = f"✅ **Successfully initiated teardown for {len(to_terminate)} instance(s)!**\n\n"
        for i in to_terminate:
            md += f"- `{i}`\n"
        return {"status": "success", "message": md}
        
    except ClientError as e:
        return {"status": "error", "message": f"❌ Teardown Failed:\n\n```text\n{str(e)}\n```"}

def deploy_vpc(params: dict, aws_creds: dict):
    region = params.get("region", "ap-south-1")
    cidr_block = params.get("cidr_block", "10.0.0.0/16")
    subnet_count = int(params.get("subnet_count", 2))
    vpc_name = params.get("vpc_name", "AICloudAgent-VPC")
    
    try:
        ec2 = boto3.client(
            "ec2",
            region_name=region,
            aws_access_key_id=aws_creds.get("access_key"),
            aws_secret_access_key=aws_creds.get("secret_key"),
        )
        
        # 1. Create VPC
        vpc_res = ec2.create_vpc(CidrBlock=cidr_block)
        vpc_id = vpc_res["Vpc"]["VpcId"]
        
        ec2.modify_vpc_attribute(VpcId=vpc_id, EnableDnsSupport={'Value': True})
        ec2.modify_vpc_attribute(VpcId=vpc_id, EnableDnsHostnames={'Value': True})
        
        ec2.create_tags(Resources=[vpc_id], Tags=[
            {"Key": "Name", "Value": vpc_name},
            {"Key": "CreatedBy", "Value": "AICloudAgent"}
        ])
        
        # 2. Create IGW
        igw_res = ec2.create_internet_gateway()
        igw_id = igw_res["InternetGateway"]["InternetGatewayId"]
        ec2.attach_internet_gateway(VpcId=vpc_id, InternetGatewayId=igw_id)
        ec2.create_tags(Resources=[igw_id], Tags=[{"Key": "Name", "Value": "AICloudAgent-IGW"}])
        
        # 3. Create Public Route Table
        rt_res = ec2.create_route_table(VpcId=vpc_id)
        rt_id = rt_res["RouteTable"]["RouteTableId"]
        ec2.create_route(RouteTableId=rt_id, DestinationCidrBlock="0.0.0.0/0", GatewayId=igw_id)
        ec2.create_tags(Resources=[rt_id], Tags=[{"Key": "Name", "Value": "AICloudAgent-Public-RT"}])
        
        # 4. Create Subnets using ipaddress
        az_res = ec2.describe_availability_zones()
        azs = [az["ZoneName"] for az in az_res["AvailabilityZones"] if az["State"] == "available"]
        
        network = ipaddress.ip_network(cidr_block)
        prefix = network.prefixlen
        # Shift /16 -> /24 natively, or dynamically split space
        new_prefix = prefix + 8 if prefix <= 16 else prefix + 1 
        if new_prefix > 28: new_prefix = 28
        
        subnets_iter = network.subnets(new_prefix=new_prefix)
        created_subnets = []
        
        for i in range(subnet_count):
            sub_cidr = str(next(subnets_iter))
            az = azs[i % len(azs)]
            
            sub_res = ec2.create_subnet(VpcId=vpc_id, CidrBlock=sub_cidr, AvailabilityZone=az)
            sub_id = sub_res["Subnet"]["SubnetId"]
            
            # Map to Public RT as per User plan overrides
            ec2.associate_route_table(SubnetId=sub_id, RouteTableId=rt_id)
            ec2.modify_subnet_attribute(SubnetId=sub_id, MapPublicIpOnLaunch={'Value': True})
            
            ec2.create_tags(Resources=[sub_id], Tags=[
                {"Key": "Name", "Value": f"AICloudAgent-Public-Subnet-{i+1}"},
                {"Key": "CreatedBy", "Value": "AICloudAgent"}
            ])
            created_subnets.append({"id": sub_id, "cidr": sub_cidr, "az": az})
            
        md = f"✅ **VPC `{vpc_name}` Deployed Successfully!**\n\n"
        md += f"**VPC ID:** `{vpc_id}` (CIDR: `{cidr_block}`)\n"
        md += f"**VPC Name:** `{vpc_name}`\n"
        md += f"**Region:** `{region}`\n"
        md += f"**Internet Gateway:** `{igw_id}` \u2705 Attached\n\n"
        md += f"### Provisioned Public Subnets (all have public IP auto-assignment):\n"
        for s in created_subnets:
            md += f"- `{s['id']}` - **{s['cidr']}** (`{s['az']}`)\n"
            
        return {"status": "success", "message": md}
        
    except ClientError as e:
        return {"status": "error", "message": f"❌ VPC Deployment Failed:\n\n```text\n{str(e)}\n```"}
