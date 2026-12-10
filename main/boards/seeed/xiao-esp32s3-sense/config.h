#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

#include <driver/gpio.h>
#include <driver/i2s_std.h>
#include <sdkconfig.h>

#define AUDIO_INPUT_SAMPLE_RATE  16000
#define AUDIO_OUTPUT_SAMPLE_RATE 24000

// Sense expansion board PDM microphone (simplex PDM RX)
#define AUDIO_PDM_MIC_GPIO_CLK  GPIO_NUM_42
#define AUDIO_PDM_MIC_GPIO_DATA GPIO_NUM_41

#if CONFIG_SEEED_XIAO_SENSE_AUDIO_BFF
// Adafruit Audio BFF (MAX98357, fixed 9 dB gain, L+R mix), simplex I2S TX
#define AUDIO_I2S_SPK_GPIO_DOUT GPIO_NUM_2  // A1 / D1
#define AUDIO_I2S_SPK_GPIO_LRCK GPIO_NUM_3  // A2 / D2
#define AUDIO_I2S_SPK_GPIO_BCLK GPIO_NUM_4  // A3 / D3
// The BFF amplifier outputs (L+R)/2: send the mono stream on both slots
#define AUDIO_I2S_SPK_SLOT_MASK I2S_STD_SLOT_BOTH
// GPIO1 (A0) is the BFF microSD CS with a 10k pull-up: no battery sensing
#define BATTERY_SENSE_ENABLED   0
// Measured on an 8 ohm 1 W speaker: volume 100 does not distort, so no cap.
// Speech averages far below full scale, and battery power lowers peak power.
// Extra output gain and limiter: CONFIG_SEEED_XIAO_SENSE_SPK_GAIN_DB
#define AUDIO_MAX_OUTPUT_VOLUME     100
#define AUDIO_DEFAULT_OUTPUT_VOLUME 100
#else
// External MAX98357A amplifier (simplex I2S TX)
#define AUDIO_I2S_SPK_GPIO_BCLK GPIO_NUM_2  // D1
#define AUDIO_I2S_SPK_GPIO_LRCK GPIO_NUM_3  // D2
#define AUDIO_I2S_SPK_GPIO_DOUT GPIO_NUM_4  // D3
#define AUDIO_I2S_SPK_SLOT_MASK I2S_STD_SLOT_LEFT
#define BATTERY_SENSE_ENABLED   1
// 1 W speaker on a 250 mAh cell: cap the output volume
#define AUDIO_MAX_OUTPUT_VOLUME     80
#define AUDIO_DEFAULT_OUTPUT_VOLUME 70
#endif

#define BOOT_BUTTON_GPIO        GPIO_NUM_0
#define VOLUME_UP_BUTTON_GPIO   GPIO_NUM_5  // D4
#define VOLUME_DOWN_BUTTON_GPIO GPIO_NUM_6  // D5

// Onboard user LED (active low)
#define BUILTIN_LED_GPIO        GPIO_NUM_21
// Optional WS2812 ring, see CONFIG_SEEED_XIAO_SENSE_WS2812_RING
#define WS2812_RING_GPIO        GPIO_NUM_7  // D8

// BAT+ -> 200k -> GPIO1 (D0, ADC1_CH0) -> 200k -> GND
#define BATTERY_ADC_UNIT        ADC_UNIT_1
#define BATTERY_ADC_CHANNEL     ADC_CHANNEL_0
#define BATTERY_UPPER_RESISTOR  200000
#define BATTERY_LOWER_RESISTOR  200000

#endif  // _BOARD_CONFIG_H_
