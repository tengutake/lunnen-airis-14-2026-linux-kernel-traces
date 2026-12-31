#!/bin/sh
set -eu
echo on > /sys/bus/hdaudio/devices/hdaudioC1D0/power/control
printf 'hdaudioC1D0' \
  > /sys/bus/hdaudio/drivers/snd_hda_codec_conexant/unbind
printf 'hdaudioC1D0' \
  > /sys/bus/hdaudio/drivers/snd_hda_codec_conexant/bind
sleep 0.1

for _ in 1 2 3 4 5; do
  echo on > /sys/bus/hdaudio/devices/hdaudioC1D0/power/control
  echo auto > /sys/bus/hdaudio/devices/hdaudioC1D0/power/control
  printf 'hdaudioC1D0' \
    > /sys/bus/hdaudio/drivers/snd_hda_codec_conexant/unbind
  sleep 0.1
  printf 'hdaudioC1D0' \
    > /sys/bus/hdaudio/drivers/snd_hda_codec_conexant/bind
  sleep 0.1
done
