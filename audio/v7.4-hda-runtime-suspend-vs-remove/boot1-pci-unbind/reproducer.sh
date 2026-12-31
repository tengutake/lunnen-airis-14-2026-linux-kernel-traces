#!/bin/sh
set -eu
for i in 1 2 3 4 5; do
  if [ -e /sys/bus/hdaudio/devices/hdaudioC1D0/power/autosuspend_delay_ms ]; then
    echo 0 > /sys/bus/hdaudio/devices/hdaudioC1D0/power/autosuspend_delay_ms || true
  fi
  echo on > /sys/bus/hdaudio/devices/hdaudioC1D0/power/control
  echo auto > /sys/bus/hdaudio/devices/hdaudioC1D0/power/control
  printf '0000:03:00.6' > /sys/bus/pci/drivers/snd_hda_intel/unbind
  sleep 0.2
  if [ "$(cat /proc/sys/kernel/tainted)" != "0" ]; then
    break
  fi
  printf '0000:03:00.6' > /sys/bus/pci/drivers/snd_hda_intel/bind
  sleep 0.5
  if [ "$(cat /proc/sys/kernel/tainted)" != "0" ]; then
    break
  fi
done
