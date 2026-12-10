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

#include <driver/i2s_pdm.h>
#include <esp_log.h>

#include <algorithm>
#include <cmath>
#include <iterator>
#include <mutex>
#include <string>
#include <vector>

#define TAG "XiaoEsp32S3Sense"

#define XIAO_SENSE_SPK_DSP                                                                  \
    (CONFIG_SEEED_XIAO_SENSE_SPK_DB_VOLUME || CONFIG_SEEED_XIAO_SENSE_SPK_GAIN_DB > 0 || \
     CONFIG_SEEED_XIAO_SENSE_SPK_LEVEL_LOG)

namespace {

#if CONFIG_SEEED_XIAO_SENSE_MIC_SLOT_RIGHT
constexpr char kMicSlotName[] = "right";
#else
constexpr char kMicSlotName[] = "left";
#endif

// PDM mic + I2S amplifier codec. The output volume never exceeds
// AUDIO_MAX_OUTPUT_VOLUME, whether set by buttons, MCP or restored from NVS.
// The ESP32-S3 PDM RX path has no hardware high-pass filter, so microphone
// samples get DC removal followed by a saturating software gain.
class XiaoSenseAudioCodec : public NoAudioCodecSimplexPdm {
public:
    XiaoSenseAudioCodec(int input_sample_rate, int output_sample_rate, gpio_num_t spk_bclk,
                        gpio_num_t spk_ws, gpio_num_t spk_dout, gpio_num_t mic_clk,
                        gpio_num_t mic_data)
        : NoAudioCodecSimplexPdm(input_sample_rate, output_sample_rate, spk_bclk, spk_ws,
                                 spk_dout, AUDIO_I2S_SPK_SLOT_MASK, mic_clk, mic_data),
          mic_gain_(std::pow(10.0f, CONFIG_SEEED_XIAO_SENSE_MIC_GAIN_DB / 20.0f)) {
        // Used until the user changes the volume (then restored from NVS)
        output_volume_ = AUDIO_DEFAULT_OUTPUT_VOLUME;
#if XIAO_SENSE_SPK_DSP
        comp_attack_ = 1.0f - std::exp(-1.0f / (0.002f * output_sample_rate));
        comp_release_ = 1.0f - std::exp(-1.0f / (0.08f * output_sample_rate));
        ESP_LOGI(TAG, "Speaker: %s volume, +%d dB gain, 4:1 above -12 dBFS, +%d dB makeup",
#if CONFIG_SEEED_XIAO_SENSE_SPK_DB_VOLUME
                 "dB",
#else
                 "square-law",
#endif
                 CONFIG_SEEED_XIAO_SENSE_SPK_GAIN_DB, CONFIG_SEEED_XIAO_SENSE_SPK_MAKEUP_DB);
#endif
#if CONFIG_SEEED_XIAO_SENSE_MIC_SLOT_RIGHT
        i2s_pdm_rx_slot_config_t slot_cfg =
            I2S_PDM_RX_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
        slot_cfg.slot_mask = I2S_PDM_SLOT_RIGHT;
        ESP_ERROR_CHECK(i2s_channel_reconfig_pdm_rx_slot(rx_handle_, &slot_cfg));
#endif
        ESP_LOGI(TAG, "PDM mic: %d dB gain (x%.2f), %s slot", CONFIG_SEEED_XIAO_SENSE_MIC_GAIN_DB,
                 mic_gain_, kMicSlotName);
    }

    void SetOutputVolume(int volume) override {
        NoAudioCodecSimplexPdm::SetOutputVolume(std::clamp(volume, 0, AUDIO_MAX_OUTPUT_VOLUME));
    }

    void Start() override {
        NoAudioCodecSimplexPdm::Start();
        output_volume_ = std::min(output_volume_, AUDIO_MAX_OUTPUT_VOLUME);
#if CONFIG_SEEED_XIAO_SENSE_SPEAKER_TEST_TONE
        PlayTestTone();
#endif
    }

#if XIAO_SENSE_SPK_DSP
    // Volume (dB scale or the stock square law) and output gain, then a 4:1
    // compressor above -12 dBFS (2 ms attack, 80 ms release), makeup gain and a
    // tanh soft clipper that approaches -1 dBFS, so the output never hard-clips.
    int Write(const int16_t* data, int samples) override {
        std::lock_guard<std::mutex> lock(data_if_mutex_);
        if (static_cast<int>(spk_buffer_.size()) < samples) {
            spk_buffer_.resize(samples);
        }
        const float gain = VolumeGain(output_volume_) * spk_gain_;
        for (int i = 0; i < samples; i++) {
            float x = data[i] * (1.0f / 32768.0f);
            float v = x * gain;
            float a = std::fabs(v);
            comp_env_ += (a - comp_env_) * (a > comp_env_ ? comp_attack_ : comp_release_);
            float comp_gain = 1.0f;
            if (comp_env_ > kCompThreshold) {
                comp_gain = std::pow(comp_env_ / kCompThreshold, 1.0f / kCompRatio - 1.0f);
            }
            float z = v * comp_gain * spk_makeup_;
            float az = std::fabs(z);
            bool soft_clipped = az > kSoftClipKnee;
            if (soft_clipped) {
                constexpr float kRange = kSoftClipCeiling - kSoftClipKnee;
                az = kSoftClipKnee + kRange * std::tanh((az - kSoftClipKnee) / kRange);
            }
            float y = std::copysign(az, z);
            spk_buffer_[i] = static_cast<int32_t>(y * 2147483647.0f);
#if CONFIG_SEEED_XIAO_SENSE_SPK_LEVEL_LOG
            spk_in_sum_sq_ += static_cast<double>(x) * x;
            spk_in_peak_ = std::max(spk_in_peak_, std::fabs(x));
            spk_out_sum_sq_ += static_cast<double>(y) * y;
            spk_out_peak_ = std::max(spk_out_peak_, std::fabs(y));
            spk_min_env_ = std::min(spk_min_env_, comp_gain);
            spk_soft_clipped_ += soft_clipped ? 1 : 0;
#endif
        }
#if CONFIG_SEEED_XIAO_SENSE_SPK_LEVEL_LOG
        spk_samples_ += samples;
        if (spk_samples_ >= output_sample_rate_) {
            LogSpeakerLevel(gain);
        }
#endif
        size_t bytes_written;
        ESP_ERROR_CHECK(i2s_channel_write(tx_handle_, spk_buffer_.data(),
                                          samples * sizeof(int32_t), &bytes_written,
                                          portMAX_DELAY));
        return bytes_written / sizeof(int32_t);
    }
#endif

    int Read(int16_t* dest, int samples) override {
        samples = NoAudioCodecSimplexPdm::Read(dest, samples);
        for (int i = 0; i < samples; i++) {
            // One-pole DC blocker (cut-off about 13 Hz at 16 kHz)
            float x = dest[i];
            dc_out_ = x - dc_in_ + 0.995f * dc_out_;
            dc_in_ = x;
            float y = dc_out_ * mic_gain_;
            int32_t out = static_cast<int32_t>(std::clamp(y, -32767.0f, 32767.0f));
            dest[i] = static_cast<int16_t>(out);
#if CONFIG_SEEED_XIAO_SENSE_MIC_LEVEL_LOG
            float raw = std::fabs(dc_out_);
            level_sum_sq_ += static_cast<double>(dc_out_) * dc_out_;
            level_raw_peak_ = std::max(level_raw_peak_, raw);
            level_peak_ = std::max(level_peak_, std::abs(out));
            level_clipped_ += (y > 32767.0f || y < -32767.0f) ? 1 : 0;
#endif
        }
#if CONFIG_SEEED_XIAO_SENSE_MIC_LEVEL_LOG
        level_samples_ += samples;
        if (level_samples_ >= input_sample_rate_) {
            LogLevel();
        }
#endif
        return samples;
    }

private:
    float mic_gain_;

#if CONFIG_SEEED_XIAO_SENSE_SPEAKER_TEST_TONE
    // 2 s beeps at 1 kHz, -6 dBFS before the volume factor, at volume 70, 90 and
    // 100 to compare loudness. The configured volume is restored afterwards.
    void PlayTestTone() {
        constexpr int kChunk = 240;
        constexpr int kFrequency = 1000;
        constexpr int kVolumes[] = {70, 90, 100};
        const int beep_chunks = output_sample_rate_ * 2 / kChunk;
        const int gap_chunks = output_sample_rate_ / kChunk;
        const int saved_volume = output_volume_;
        int16_t buffer[kChunk];
        int phase = 0;
        EnableOutput(true);
        for (int volume : kVolumes) {
            output_volume_ = volume;
            ESP_LOGI(TAG, "Test tone: %d Hz -6 dBFS, %d Hz sample rate, volume %d", kFrequency,
                     output_sample_rate_, volume);
            for (int c = 0; c < beep_chunks; c++) {
                for (int i = 0; i < kChunk; i++) {
                    float t = 2.0f * static_cast<float>(M_PI) * kFrequency * phase /
                              output_sample_rate_;
                    buffer[i] = static_cast<int16_t>(16384.0f * std::sin(t));
                    phase = (phase + 1) % output_sample_rate_;
                }
                Write(buffer, kChunk);
            }
            std::fill(std::begin(buffer), std::end(buffer), 0);
            for (int c = 0; c < gap_chunks; c++) {
                Write(buffer, kChunk);
            }
        }
        output_volume_ = saved_volume;
        EnableOutput(false);
        ESP_LOGI(TAG, "Test tone done");
    }
#endif
    float dc_in_ = 0;
    float dc_out_ = 0;

#if XIAO_SENSE_SPK_DSP
    static constexpr float kCompThreshold = 0.251f;   // -12 dBFS
    static constexpr float kCompRatio = 4.0f;
    static constexpr float kSoftClipKnee = 0.6f;      // -4.4 dBFS, linear below
    static constexpr float kSoftClipCeiling = 0.891f;  // -1 dBFS
    float spk_gain_ = std::pow(10.0f, CONFIG_SEEED_XIAO_SENSE_SPK_GAIN_DB / 20.0f);
    float spk_makeup_ = std::pow(10.0f, CONFIG_SEEED_XIAO_SENSE_SPK_MAKEUP_DB / 20.0f);
    float comp_env_ = 0;
    float comp_attack_ = 0;
    float comp_release_ = 0;
    std::vector<int32_t> spk_buffer_;

    static float VolumeGain(int volume) {
        if (volume <= 0) {
            return 0;
        }
#if CONFIG_SEEED_XIAO_SENSE_SPK_DB_VOLUME
        // 1..100 maps evenly onto -40..0 dB
        return std::pow(10.0f, -2.0f * (100 - volume) / 100.0f);
#else
        float v = volume / 100.0f;
        return v * v;
#endif
    }

#if CONFIG_SEEED_XIAO_SENSE_SPK_LEVEL_LOG
    double spk_in_sum_sq_ = 0;
    double spk_out_sum_sq_ = 0;
    float spk_in_peak_ = 0;
    float spk_out_peak_ = 0;
    float spk_min_env_ = 1.0f;
    int spk_soft_clipped_ = 0;
    int spk_samples_ = 0;

    static float ToDb(double value) {
        return value > 0 ? 20.0f * std::log10(static_cast<float>(value)) : -96.0f;
    }

    // Power assumes a 0 dBFS sine gives about 1.4 W (MAX98357, 9 dB, 5 V, 8 ohm).
    void LogSpeakerLevel(float gain) {
        double in_rms = std::sqrt(spk_in_sum_sq_ / spk_samples_);
        double out_rms = std::sqrt(spk_out_sum_sq_ / spk_samples_);
        float watts = 1.4f * static_cast<float>(out_rms * out_rms / 0.5);
        ESP_LOGI(TAG,
                 "SPK level: in rms %.1f peak %.1f dBFS | vol %d gain %.1f dB | out rms %.1f "
                 "peak %.1f dBFS | comp max %.1f dB | soft clip %.1f%% | ~%.3f W",
                 ToDb(in_rms), ToDb(spk_in_peak_), output_volume_, ToDb(gain), ToDb(out_rms),
                 ToDb(spk_out_peak_), ToDb(spk_min_env_),
                 100.0f * spk_soft_clipped_ / spk_samples_, watts);
        spk_in_sum_sq_ = 0;
        spk_out_sum_sq_ = 0;
        spk_in_peak_ = 0;
        spk_out_peak_ = 0;
        spk_min_env_ = 1.0f;
        spk_soft_clipped_ = 0;
        spk_samples_ = 0;
    }
#endif
#endif

#if CONFIG_SEEED_XIAO_SENSE_MIC_LEVEL_LOG
    double level_sum_sq_ = 0;
    float level_raw_peak_ = 0;
    int32_t level_peak_ = 0;
    int level_clipped_ = 0;
    int level_samples_ = 0;

    static float ToDbfs(double value) {
        return value > 0 ? 20.0f * std::log10(static_cast<float>(value) / 32768.0f) : -96.0f;
    }

    void LogLevel() {
        double raw_rms = std::sqrt(level_sum_sq_ / level_samples_);
        ESP_LOGI(TAG,
                 "MIC level [%s]: raw rms %.1f dBFS peak %.1f dBFS | gained rms %.1f dBFS "
                 "peak %.1f dBFS | clipped %d/%d",
                 DeviceStateName(Application::GetInstance().GetDeviceState()), ToDbfs(raw_rms),
                 ToDbfs(level_raw_peak_), ToDbfs(raw_rms * mic_gain_), ToDbfs(level_peak_),
                 level_clipped_, level_samples_);
        level_sum_sq_ = 0;
        level_raw_peak_ = 0;
        level_peak_ = 0;
        level_clipped_ = 0;
        level_samples_ = 0;
    }

    static const char* DeviceStateName(DeviceState state) {
        switch (state) {
            case kDeviceStateIdle:
                return "idle";
            case kDeviceStateListening:
                return "listening";
            case kDeviceStateSpeaking:
                return "speaking";
            case kDeviceStateConnecting:
                return "connecting";
            default:
                return "other";
        }
    }
#endif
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
#if BATTERY_SENSE_ENABLED
        battery_monitor_ = new AdcBatteryMonitor(BATTERY_ADC_UNIT, BATTERY_ADC_CHANNEL,
                                                 BATTERY_UPPER_RESISTOR, BATTERY_LOWER_RESISTOR,
                                                 GPIO_NUM_NC);
#endif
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
        if (battery_monitor_ == nullptr) {
            return false;
        }
        // No charge-status pin is wired, so charging state is unknown.
        charging = battery_monitor_->IsCharging();
        discharging = battery_monitor_->IsDischarging();
        level = battery_monitor_->GetBatteryLevel();
        return true;
    }
};

DECLARE_BOARD(XiaoEsp32S3SenseBoard);
