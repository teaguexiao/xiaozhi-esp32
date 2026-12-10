#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

#include <driver/gpio.h>

#define AUDIO_INPUT_SAMPLE_RATE  16000
#define AUDIO_OUTPUT_SAMPLE_RATE 24000

// Sense expansion board PDM microphone (simplex PDM RX)
#define AUDIO_PDM_MIC_GPIO_CLK  GPIO_NUM_42
#define AUDIO_PDM_MIC_GPIO_DATA GPIO_NUM_41

// External MAX98357A amplifier (simplex I2S TX)
#define AUDIO_I2S_SPK_GPIO_BCLK GPIO_NUM_2  // D1
#define AUDIO_I2S_SPK_GPIO_LRCK GPIO_NUM_3  // D2
#define AUDIO_I2S_SPK_GPIO_DOUT GPIO_NUM_4  // D3

// 1 W speaker on a 250 mAh cell: cap the output volume
#define AUDIO_MAX_OUTPUT_VOLUME 80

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
