# Seeed XIAO ESP32S3 Sense

Board type `seeed/xiao-esp32s3-sense` for the XIAO ESP32S3 Sense
(ESP32-S3R8: 8 MB Octal PSRAM, 8 MB flash) with the Sense expansion board's
PDM microphone and an external MAX98357A I2S amplifier. Wi-Fi only, no display.

## Wiring

| Function | XIAO pin | GPIO | Notes |
| --- | --- | --- | --- |
| PDM mic CLK | (Sense board) | 42 | onboard, no wiring |
| PDM mic DATA | (Sense board) | 41 | onboard, no wiring |
| MAX98357A BCLK | D1 | 2 | |
| MAX98357A LRC | D2 | 3 | |
| MAX98357A DIN | D3 | 4 | |
| MAX98357A VIN / GND | 3V3 or 5V / GND | | 8 Ω 1 W speaker |
| Talk / wake (BOOT) | BOOT | 0 | onboard |
| Volume + | D4 | 5 | button to GND, internal pull-up |
| Volume − | D5 | 6 | button to GND, internal pull-up |
| Battery sense | D0 | 1 | BAT+ → 200 k → GPIO1 → 200 k → GND |
| Status LED | (onboard) | 21 | user LED, active low |
| WS2812 ring DIN (optional) | D8 | 7 | disabled by default |

Controls: BOOT click toggles chat (during startup it enters Wi-Fi
provisioning); Volume +/− step 10, long press = max/mute.

Notes:

- Output volume is capped at 80 (`AUDIO_MAX_OUTPUT_VOLUME` in `config.h`) for the
  1 W speaker and small battery. Wi-Fi TX power is limited to 15 dBm in
  `config.json` to reduce current peaks.
- Battery level uses a 1S Li-ion curve (about 3.3–4.2 V). No charge-status pin is
  wired, so charging state is estimated in software.
- GPIO21 is also the Sense board's microSD CS; do not use the SD card with this
  firmware. GPIO3 is an ESP32-S3 strapping pin; MAX98357A LRC does not pull it at
  reset, so it is fine here.
- The PDM microphone gets DC removal plus +24 dB saturating software gain
  (`CONFIG_SEEED_XIAO_SENSE_MIC_GAIN_DB`, 0–30). Enable
  `CONFIG_SEEED_XIAO_SENSE_MIC_LEVEL_LOG` to print RMS/peak dBFS once per
  second; a quiet room measured about -59 dBFS raw (-35 dBFS after gain).
- To use the WS2812 ring instead of the onboard LED, enable
  `CONFIG_SEEED_XIAO_SENSE_WS2812_RING` (and set
  `CONFIG_SEEED_XIAO_SENSE_WS2812_COUNT`) in menuconfig under
  *Xiaozhi Assistant*.

## Adafruit Audio BFF variant

Build `xiao-esp32s3-sense-audiobff` (sets `CONFIG_SEEED_XIAO_SENSE_AUDIO_BFF`)
for a XIAO ESP32S3 with the Adafruit Audio BFF (product 5769) stacked on the
back. Checked against the BFF schematic (JP1):

| BFF pin | XIAO pin | GPIO | Function |
| --- | --- | --- | --- |
| A0 | D0 | 1 | microSD CS (10 k pull-up), unused |
| A1 | D1 | 2 | MAX98357 DIN |
| A2 | D2 | 3 | MAX98357 LRC |
| A3 | D3 | 4 | MAX98357 BCLK |

- BCLK and DIN are swapped compared with the default wiring above.
- Battery sensing on GPIO1 is disabled (it is the BFF SD chip select). The SD
  card is not used.
- The BFF amplifier gain is fixed at 9 dB and outputs (L+R)/2, so this variant
  sends the mono stream on both I2S slots (a single slot would be 6 dB
  quieter).
- Volume uses a dB scale (`CONFIG_SEEED_XIAO_SENSE_SPK_DB_VOLUME`: 1–100 maps
  to −40..0 dB, 4 dB per step of 10). The output stage then applies +12 dB
  (`CONFIG_SEEED_XIAO_SENSE_SPK_GAIN_DB`), a 4:1 compressor above −12 dBFS
  (2 ms attack, 80 ms release), +7 dB makeup
  (`CONFIG_SEEED_XIAO_SENSE_SPK_MAKEUP_DB`) and a tanh soft clipper that
  approaches −1 dBFS, so it never hard-clips. Default volume is 100 with no
  cap (`AUDIO_DEFAULT_OUTPUT_VOLUME` / `AUDIO_MAX_OUTPUT_VOLUME` in
  `config.h`); the default applies until a volume is saved to NVS.
- Measured with `CONFIG_SEEED_XIAO_SENSE_SPK_LEVEL_LOG`: server TTS averages
  about −17 dBFS RMS with peaks near 0 dBFS. The output is about −9 dBFS RMS
  with peaks at −1 dBFS (compression up to 16 dB, soft clipping on about 13%
  of samples), about 0.35 W average into 8 Ω (0 dBFS sine taken as 1.4 W).
  Raising the makeup adds roughly 0.75 dB and 25% power per dB. For more
  loudness without more distortion, bridge the BFF GAIN jumper SJ1 (middle
  pad to GND = 12 dB, no trace to cut) or use a more sensitive speaker in an
  enclosure.
- `CONFIG_WIFI_LOG_FORWARD` (on by default for this variant) also broadcasts
  every log line on the local subnet, UDP port 51515, with Wi-Fi names and
  passwords masked. Watch it without USB using
  `tools/jarvis-monitor/xiaozhi_monitor.py --wifi`. Anyone on the same LAN can
  read these logs; turn the option off if that is not acceptable.
- `CONFIG_SEEED_XIAO_SENSE_SPEAKER_TEST_TONE` plays 1 kHz beeps at volume 70,
  90 and 100 at boot to check the speaker without the server.
- Volume buttons on GPIO5/6 and the Sense PDM microphone are unchanged. Without
  the Sense expansion board there is no microphone.

```sh
python3 scripts/build.py seeed/xiao-esp32s3-sense --name xiao-esp32s3-sense-audiobff \
    --language zh-CN --wake-word wn9_jarvis_tts
```

## Build and flash

Requires ESP-IDF v6.0.1 or newer (`release/v6.1` recommended).

```sh
source /path/to/esp-idf/export.sh
python3 scripts/build.py seeed/xiao-esp32s3-sense --name xiao-esp32s3-sense
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

### Wake word

Wake words are chosen at build time, not in `config.json`. For "Jarvis"
(ESP-SR WakeNet `wn9_jarvis_tts`, fits the 2 MB assets partition):

```sh
python3 scripts/build.py seeed/xiao-esp32s3-sense --name xiao-esp32s3-sense \
    --language zh-CN --wake-word wn9_jarvis_tts
```

MultiNet pinyin commands (`--wake-word custom --custom-wake-word
"jia wei si;zha wei si" --custom-wake-word-display 贾维斯`) need a Chinese
MultiNet model of at least 2.1 MB, which does not fit the 2 MB assets
partition of `partitions/v2/8m.csv`.

Manual alternative:

```sh
idf.py set-target esp32s3
idf.py menuconfig   # Xiaozhi Assistant -> Board Type -> Seeed XIAO ESP32-S3 Sense
                    # also: 8 MB flash, partitions/v2/8m.csv, Octal PSRAM 80 MHz
idf.py build flash monitor
```

If the port does not appear, hold BOOT while plugging in USB.
