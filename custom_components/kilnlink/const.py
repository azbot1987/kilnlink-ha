"""Constants for the KilnLink (unofficial) integration."""

DOMAIN = "kilnlink"

CLAIM_API = "https://api.kilnlink.com"
KILN_API = "https://kiln.bartinst.com"
# Public app identifier from the www.kilnlink.com web app (v2.12.0).
APP_INFO = "com.skutt.kilnlinkprem,$2b$10$n8aVufFUov9SlJsZVVrAfuySAj774hXtez8w9DyT2GrGb/92..k7q"

CONF_SCAN_INTERVAL = "scan_interval"
DEFAULT_SCAN_INTERVAL = 60  # seconds; be gentle with an undocumented API
MIN_SCAN_INTERVAL = 30

# Fired on the HA event bus whenever a kiln's mode changes.
EVENT_MODE_CHANGED = "kilnlink_mode_changed"
# Fired when a firing finishes (latest_firing.ended goes false -> true).
EVENT_FIRING_ENDED = "kilnlink_firing_ended"

# Data older than this means the kiln hasn't reported to the cloud recently.
STALE_AFTER_MINUTES = 15
