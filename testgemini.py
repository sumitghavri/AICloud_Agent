import os
import sys
from dotenv import load_dotenv

# Force Python to refresh its view of the site-packages
import site
from importlib import reload
reload(site)

try:
    # We try the dot-import which is more stable for namespace packages
    import google.genai as genai
    from google.genai import types
    print("✅ Success: Google GenAI found via dot-import.")
except ImportError:
    try:
        from google import genai
        from google.genai import types
        print("✅ Success: Google GenAI found via standard import.")
    except ImportError:
        print("❌ Still failing. Python cannot see the 'genai' folder inside 'google'.")
        # Diagnostic: Show where Python is looking for 'google'
        import google
        print(f"DEBUG: 'google' package is being loaded from: {google.__path__}")
        sys.exit(1)

load_dotenv()
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

if __name__ == "__main__":
    try:
        response = client.models.generate_content(
            model="gemini-3-flash-preview",
            contents="Say 'System Online' if you can read this."
        )
        print(f"🚀 Gemini Response: {response.text}")
    except Exception as e:
        print(f"❌ API Error: {e}")