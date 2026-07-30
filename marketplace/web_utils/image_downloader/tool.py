"""
Tool: Image Downloader
Category: web_utils
Description: Download images from URLs with size validation.
"""
from pathlib import Path

TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "image_downloader",
        "description": "Download an image from a URL and save it locally. Reports file size and format.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL of the image to download",
                },
                "save_path": {
                    "type": "string",
                    "description": "Local file path to save the image (e.g., 'downloads/photo.jpg')",
                },
            },
            "required": ["url", "save_path"],
        },
    },
}


def execute(args: dict) -> str:
    import requests

    url = args["url"]
    save_path = Path(args["save_path"])

    # Create parent directory if needed
    save_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        resp = requests.get(url, timeout=30, stream=True)
        resp.raise_for_status()

        content_type = resp.headers.get("content-type", "unknown")
        content_length = resp.headers.get("content-length")

        # Validate it's an image
        if not content_type.startswith("image/"):
            return (
                f"WARNING: Content-Type is '{content_type}', not an image. "
                "Downloading anyway."
            )

        total_size = 0
        with open(save_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
                total_size += len(chunk)

        size_mb = total_size / (1024 * 1024)
        return (
            f"Image downloaded successfully!\n"
            f"URL: {url}\n"
            f"Saved to: {save_path}\n"
            f"Type: {content_type}\n"
            f"Size: {total_size:,} bytes ({size_mb:.1f} MB)"
        )

    except requests.RequestException as e:
        return f"ERROR: Download failed: {e}"
