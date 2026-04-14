"""
Standalone AWS Connectivity Verifier
Run this script DIRECTLY from the terminal (not Streamlit) to:
1. Test that boto3 can reach your AWS account
2. List any EC2 instances in ap-south-1
3. Check IAM permissions

Usage:
    python verify_aws.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load .env
from dotenv import load_dotenv
load_dotenv()

import getpass
import sqlite3
from auth.register import _derive_fernet_key, _decrypt
import boto3
from botocore.exceptions import ClientError, NoCredentialsError

def verify_aws():
    print("\n🔍 AWS Connectivity Verifier")
    print("=" * 50)
    
    # Step 1: Load credentials from DB
    print("\n[1/4] Loading credentials from database...")
    username = input("Enter your username: ").strip()
    password = getpass.getpass("Enter your master password: ")
    
    conn = sqlite3.connect("db/users.db")
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    
    if not row:
        print(f"❌ User '{username}' not found in database.")
        return
    
    row_dict = dict(row)
    salt = bytes.fromhex(row_dict["kdf_salt"])
    fernet_key = _derive_fernet_key(password, salt)
    
    try:
        access_key = _decrypt(row_dict.get("aws_access_key_enc", ""), fernet_key) if row_dict.get("aws_access_key_enc") else None
        secret_key = _decrypt(row_dict.get("aws_secret_key_enc", ""), fernet_key) if row_dict.get("aws_secret_key_enc") else None
    except Exception as e:
        print(f"❌ Decryption failed: {e}")
        return
    
    region = row_dict.get("aws_region", "ap-south-1")
    
    print(f"\n✅ Credentials decrypted for user: {username}")
    print(f"   Access Key Preview: {(access_key or '')[:8]}...")
    print(f"   Region: {region}")
    
    if not access_key or not secret_key:
        print("\n⚠️  No AWS credentials stored in profile!")
        print("   Please sign in to the app and go to Profile → AWS to add them.")
        return
    
    # Step 2: Test AWS connection
    print("\n[2/4] Testing boto3 connection to AWS...")
    try:
        sts = boto3.client(
            "sts",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region
        )
        identity = sts.get_caller_identity()
        print(f"✅ Connected to AWS!")
        print(f"   Account ID:  {identity['Account']}")
        print(f"   ARN:         {identity['Arn']}")
        print(f"   UserID:      {identity['UserId']}")
    except NoCredentialsError:
        print("❌ No credentials. Check your Access Key/Secret Key.")
        return
    except ClientError as e:
        print(f"❌ AWS Error: {e}")
        return
    
    # Step 3: List EC2 instances
    print(f"\n[3/4] Listing EC2 instances in {region}...")
    try:
        ec2 = boto3.client(
            "ec2",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region
        )
        resp = ec2.describe_instances(
            Filters=[{"Name": "tag:CreatedBy", "Values": ["AICloudAgent"]}]
        )
        instances = []
        for reservation in resp["Reservations"]:
            for inst in reservation["Instances"]:
                instances.append(inst)
        
        if not instances:
            print("   No instances tagged 'AICloudAgent' found in this region.")
            print("   (No deployment has been executed yet by this agent.)")
        else:
            print(f"   Found {len(instances)} instance(s) created by AICloudAgent:")
            for inst in instances:
                name = next((t["Value"] for t in inst.get("Tags", []) if t["Key"] == "Name"), "unnamed")
                print(f"   - ID: {inst['InstanceId']} | State: {inst['State']['Name']} | IP: {inst.get('PublicIpAddress','N/A')} | Name: {name}")
    except ClientError as e:
        print(f"❌ EC2 list failed: {e}")
    
    # Step 4: Check IAM permissions  
    print("\n[4/4] Checking required IAM permissions...")
    required_actions = [
        ("ec2", "describe_instances", {}),
    ]
    try:
        iam = boto3.client(
            "iam",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region
        )
        # Just try getting account summary - if this works the IAM user is valid
        iam.get_account_summary()
        print("✅ IAM access confirmed.")
    except ClientError as e:
        if "AccessDenied" in str(e):
            print("⚠️  IAM summary denied (normal for restricted IAM users).")
            print("   Your credentials are valid but may have limited IAM introspection rights.")
            print("   This is fine as long as EC2 permissions are granted.")
        else:
            print(f"⚠️  {e}")
    
    print("\n✅ Verification complete!")
    print("\nIf you want to trigger a real deployment now:")
    print("  1. Open the app at http://localhost:8503")
    print("  2. Type: 'Deploy an ubuntu server called test-server'")
    print("  3. Confirm with 'yes'")
    print("  4. Re-run this script to see the live instance appear in step [3/4]")

if __name__ == "__main__":
    verify_aws()
