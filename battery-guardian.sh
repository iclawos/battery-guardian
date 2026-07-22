#!/bin/bash
cd "$(dirname "$0")"
export BATTERY_HELPER_PW="12345678"
exec python3 -m battery_guardian
