$env:PUSHOVER_API_TOKEN = "your_app_token"
$env:PUSHOVER_USER_KEY = "your_user_key"

# Cycle automatically with a 4-second delay (default)
uv run cycle_pushover_sounds.py --skip-none

# Or step through manually so longer sounds don't get cut off
uv run cycle_pushover_sounds.py --interactive --skip-none

# Target a single device
uv run cycle_pushover_sounds.py --device iphone --delay 5