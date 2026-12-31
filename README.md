# Lunnen Airis 14 (2026) Linux Kernel Traces

Raw, unmodified kernel logs, ftrace captures, task stacks, codec dumps, and
kernel `.config` files supporting upstream Linux kernel bug reports and patch
series captured on a Lunnen Airis 14 laptop (DMI: `Lunnen LL4FAWG03/LL4FAWG03`,
BIOS `8.07`).

## Directory layout

- `audio/v7.4-hda-runtime-suspend-vs-remove/` -- HDA runtime suspend vs
  codec/PCI removal KASAN UAF and NULL-deref Oops on unpatched Linux 7.4
  (`87b69755cfd3`, 4 fresh-boot runs, `codec#0`, `.config`).
- `audio/v7.4-hda-in-pm-deadlock/` -- HDA `in_pm` runtime-PM D-state
  self-deadlock on unbind/rebind (unpatched Linux 7.4 capture 2a, prior-fault-
  free capture 2b with 3,645 ftrace events and 4 worker stacks, negative
  controls, `.config`).
- `audio/v7.4-hda-in-pm-suspend-verb-race/` -- Unprivileged
  `SNDRV_CTL_IOCTL_ELEM_WRITE` vs `hda_call_codec_suspend()` race on unpatched
  Linux 7.4 (`ftrace`, `dmesg`, worker script).
- `audio/v7.4-hda-ctl-teardown-ab/` -- A/B control-ioctl unbind teardown test
  (unpatched Linux 7.4 Oops vs patched 20/20 cycles, plus live-TV HDMI ELD).
