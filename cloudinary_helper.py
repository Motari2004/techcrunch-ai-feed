import cloudinary
import cloudinary.uploader
from dotenv import load_dotenv

load_dotenv()

# Cloudinary automatically reads CLOUDINARY_URL from .env
cloudinary.config(secure=True)

def rehost_image(original_url):
    """Uploads a remote image to Cloudinary to bypass hotlink protection."""
    if not original_url:
        return None
    try:
        response = cloudinary.uploader.upload(
            original_url,
            folder="ai_news_daily",
            unique_filename=True,
            overwrite=False
        )
        return response.get("secure_url")
    except Exception as e:
        print(f"Cloudinary upload failed for {original_url}: {e}")
        return None
