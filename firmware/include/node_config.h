#pragma once
// Identity of this helmet-sensing node (NOT secret -- safe to commit).
// In the fixed-node deployment, each physical node has a unique NODE_ID whose
// ZONE_ID maps to a known map location (used by the PC dashboard heatmap).

#define NODE_ID    "HELMET-1"
#define ZONE_ID    "gate-A"
#define FW_VERSION "0.2-m2"

// How often the node publishes a status heartbeat (ms).
static const unsigned long HEARTBEAT_MS = 10000;
