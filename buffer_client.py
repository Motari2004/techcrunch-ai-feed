import os
import json
import requests
from dotenv import load_dotenv
from cloudinary_helper import rehost_image

load_dotenv()

BUFFER_TOKEN = os.getenv("BUFFER_TOKEN", "")
PROFILE_ID = os.getenv("BUFFER_PROFILE_ID", "")
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"

GRAPHQL_URL = "https://api.buffer.com/graphql"

def build_message(article):
    title = (article.get("title") or "").strip()
    link = (article.get("link") or "").strip()
    summary = (article.get("summary") or "").strip()
    if len(summary) > 200:
        summary = summary[:197].rsplit(" ", 1)[0] + "..."
    
    return (
        f"{title}\n\n"
        f"{summary}\n\n"
        f"Read more → {link}\n\n"
        f"#AI #ArtificialIntelligence #AINews"
    )
def post_article(article):
    """Queue an article to Buffer via GraphQL. Returns (ok, payload_or_error)."""
    print("\n" + "="*50)
    print("BUFFER POST STARTED")
    print("="*50)

    if not BUFFER_TOKEN or not PROFILE_ID:
        print("ERROR: Missing BUFFER_TOKEN or BUFFER_PROFILE_ID in .env")
        return False, "Missing BUFFER_TOKEN or BUFFER_PROFILE_ID"

    message = build_message(article)
    image_url = article.get("post_image") or article.get("image") or ""

    query = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post { id status }
        }
        ... on MutationError {
          message
        }
      }
    }
    """

    variables = {
        "input": {
            "channelId": PROFILE_ID,
            "text": message,
            "schedulingType": "automatic",
            "mode": "shareNow",  # Changed to shareNow for immediate posting
            "metadata": {
                "facebook": {
                    "type": "post"
                }
            }
        }
    }

    if image_url:
        print("Re-hosting image on Cloudinary to bypass hotlink protection...")
        cdn_url = rehost_image(image_url)
        if not cdn_url:
            print("Warning: Cloudinary upload failed. Posting without image.")
        else:
            print(f"Cloudinary URL generated: {cdn_url[:60]}...")
            variables["input"]["assets"] = [
                {
                    "image": {
                        "url": cdn_url
                    }
                }
            ]

    payload = {
        "query": query,
        "variables": variables
    }

    print(f"URL: {GRAPHQL_URL}")
    print(f"TARGET CHANNEL: {PROFILE_ID}")
    print(f"DRY_RUN: {DRY_RUN}")
    print(f"IMAGE INCLUDED: {'Yes' if image_url else 'No'}")
    print(f"TEXT PREVIEW: {message[:80]}...")

    if DRY_RUN:
        print("\n[DRY RUN] Payload that WOULD be sent:")
        print(json.dumps(payload, indent=2))
        print("="*50 + "\n")
        return True, {"dry_run": True, "payload": payload}

    headers = {
        "Authorization": f"Bearer {BUFFER_TOKEN}",
        "Content-Type": "application/json"
    }

    try:
        print("\nSending request to Buffer...")
        r = requests.post(GRAPHQL_URL, json=payload, headers=headers, timeout=30)
        
        print(f"HTTP STATUS: {r.status_code}")
        
        if r.status_code != 200:
            print(f"ERROR BODY: {r.text}")
            print("="*50 + "\n")
            return False, f"HTTP {r.status_code}: {r.text}"

        data = r.json()
        print("\nRESPONSE JSON:")
        print(json.dumps(data, indent=2))
        print("="*50 + "\n")

        if "errors" in data:
            error_msg = data["errors"][0].get("message", "Unknown GraphQL Error")
            return False, f"GraphQL Error: {error_msg}"

        result = data.get("data", {}).get("createPost", {})
        
        if "message" in result:
            return False, f"Buffer Error: {result['message']}"
            
        return True, result.get("post", {})
        
    except Exception as e:
        print(f"EXCEPTION: {str(e)}")
        print("="*50 + "\n")
        return False, str(e)