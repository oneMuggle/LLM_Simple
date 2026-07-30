"""
Tool: URL Shortener
Category: web_utils
Description: Shorten long URLs using free services.
"""
TOOL_DEFINITION = {
    "type": "function",
    "function": {
        "name": "url_shortener",
        "description": "Shorten a long URL using the TinyURL service. Returns the shortened URL.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The long URL to shorten",
                },
            },
            "required": ["url"],
        },
    },
}


def execute(args: dict) -> str:
    url = args["url"]

    # Use TinyURL's API (no auth required)
    api_url = f"https://tinyurl.com/api-create.php?url={url}"

    try:
        import requests
        resp = requests.get(api_url, timeout=10)
        resp.raise_for_status()
        short_url = resp.text.strip()
        return f"Shortened URL:\n  Original: {url}\n  Short:    {short_url}"
    except Exception as e:
        # Fallback: return the original URL with a note
        return f"ERROR: Failed to shorten URL: {e}\nOriginal URL: {url}"
