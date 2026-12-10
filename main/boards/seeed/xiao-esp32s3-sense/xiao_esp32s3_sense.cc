#include "adc_battery_monitor.h"
#include "application.h"
#include "assets/lang_config.h"
#include "button.h"
#include "codecs/no_audio_codec.h"
#include "config.h"
#include "display/display.h"
#include "wifi_board.h"

#if CONFIG_SEEED_XIAO_SENSE_WS2812_RING
#include "led/circular_strip.h"
#else
#include "led/gpio_led.h"
#endif

#include <esp_log.h>

#include <algorithm>
#include <string>

#define TAG "XiaoEsp32S3Sense"

namespace {

// PDM mic + I2S amplifier codec whose output volume never exceeds
// AUDIO_MAX_OUTPUT_VOLUME, whether set by buttons, MCP or restored from NVS.
class XiaoSenseAudioCodec : public NoAudioCodecSimplexPdm {
public:
    using NoAudioCodecSimplexPdm::NoAudioCodecSimplexPdm;

    void SetOutputVolume(int volume) override {
        NoAudioCodecSimplexPdm::SetOutputVolume(std::clamp(volume, 0, AUDIO_MAX_OUTPUT_VOLUME));
    }

    void Start() override {
        NoAudioCodecSimplexPdm::Start();
        output_volume_ = std::min(output_volume_, AUDIO_MAX_OUTPUT_VOLUME);
    }
};

}  // namespace

class XiaoEsp32S3SenseBoard : public WifiBoard {
private:
    Button boot_button_;
    Button volume_up_button_;
    Button volume_down_button_;
    AdcBatteryMonitor* battery_monitor_ = nullptr;

    void ShowVolume(int volume) {
        GetDisplay()->ShowNotification(Lang::Strings::VOLUME + std::to_string(volume));
    }

    void InitializeButtons() {
        boot_button_.OnClick([this]() {
            auto& app = Application::GetInstance();
            if (app.GetDeviceState() == kDeviceStateStarting) {
                EnterWifiConfigMode();
                return;
            }
            app.ToggleChatState();
        });

        volume_up_button_.OnClick([this]() {
            auto codec = GetAudioCodec();
            codec->SetOutputVolume(codec->output_volume() + 10);
            ShowVolume(codec->output_volume());
        });
        volume_up_button_.OnLongPress([this]() {
            GetAudioCodec()->SetOutputVolume(AUDIO_MAX_OUTPUT_VOLUME);
            GetDisplay()->ShowNotification(Lang::Strings::MAX_VOLUME);
        });

        volume_down_button_.OnClick([this]() {
            auto codec = GetAudioCodec();
            codec->SetOutputVolume(codec->output_volume() - 10);
            ShowVolume(codec->output_volume());
        });
        volume_down_button_.OnLongPress([this]() {
            GetAudioCodec()->SetOutputVolume(0);
            GetDisplay()->ShowNotification(Lang::Strings::MUTED);
        });
    }

public:
    XiaoEsp32S3SenseBoard()
        : boot_button_(BOOT_BUTTON_GPIO),
          volume_up_button_(VOLUME_UP_BUTTON_GPIO),
          volume_down_button_(VOLUME_DOWN_BUTTON_GPIO) {
        battery_monitor_ = new AdcBatteryMonitor(BATTERY_ADC_UNIT, BATTERY_ADC_CHANNEL,
                                                 BATTERY_UPPER_RESISTOR, BATTERY_LOWER_RESISTOR,
                                                 GPIO_NUM_NC);
        InitializeButtons();
    }

    Led* GetLed() override {
#if CONFIG_SEEED_XIAO_SENSE_WS2812_RING
        static CircularStrip led(WS2812_RING_GPIO, CONFIG_SEEED_XIAO_SENSE_WS2812_COUNT);
#else
        static GpioLed led(BUILTIN_LED_GPIO, 1);  // user LED is active low
#endif
        return &led;
    }

    AudioCodec* GetAudioCodec() override {
        static XiaoSenseAudioCodec audio_codec(AUDIO_INPUT_SAMPLE_RATE, AUDIO_OUTPUT_SAMPLE_RATE,
                                               AUDIO_I2S_SPK_GPIO_BCLK, AUDIO_I2S_SPK_GPIO_LRCK,
                                               AUDIO_I2S_SPK_GPIO_DOUT, AUDIO_PDM_MIC_GPIO_CLK,
                                               AUDIO_PDM_MIC_GPIO_DATA);
        return &audio_codec;
    }

    bool GetBatteryLevel(int& level, bool& charging, bool& discharging) override {
        // No charge-status pin is wired, so charging state is unknown.
        charging = battery_monitor_->IsCharging();
        discharging = battery_monitor_->IsDischarging();
        level = battery_monitor_->GetBatteryLevel();
        return true;
    }
};

DECLARE_BOARD(XiaoEsp32S3SenseBoard);
