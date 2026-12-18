# 贾维斯盒子监视器

`xiaozhi_monitor.py` 读贾维斯盒子（XIAO ESP32-S3 Sense + Audio BFF）的日志，
只把人能看懂的部分显示出来：

| 图标 | 含义 |
| --- | --- |
| 👂 听到 | 盒子识别到的话（`Application: >>`） |
| 🔊 回答 | 服务器的回答（`Application: <<`） |
| ⚡ 唤醒 | 听到唤醒词 |
| • 状态 | 待机 / 聆听中 / 说话中 等状态切换 |
| 🔈 喇叭 | 喇叭音量和输出电平（`SPK level`） |
| 🎙 麦克风 | 麦克风电平（`MIC level`，加 `--levels` 才显示） |
| 🔄 重启 / 🪫 掉电 / 💥 崩溃 / ❌ 错误 | 出问题时 |

有两种收日志的方式：插 USB 读串口，或者只连 Wi-Fi 从局域网收。两种方式显示的内容一样。

## 准备

- USB 模式需要 `pyserial`。esptool 自带的 Python 里已经有了：

  ```sh
  /opt/homebrew/Cellar/esptool/5.2.0/libexec/bin/python -I xiaozhi_monitor.py --levels
  ```

  或者 `pip3 install pyserial`。
- Wi-Fi 模式只用 Python 3.8+ 自带的库，不需要装东西。

## USB 模式（默认）

```sh
python3 xiaozhi_monitor.py            # 精简显示
python3 xiaozhi_monitor.py --levels   # 加上每秒的麦克风电平
python3 xiaozhi_monitor.py --raw      # 原始日志全部显示
```

- 打开串口时盒子会重启一次。
- 监视器开着时串口被占用，不能烧录固件。先按 Ctrl+C 退出。
- 拔掉 USB 后会自动等它重新接上。

## Wi-Fi 模式（不插 USB）

固件打开了 `CONFIG_WIFI_LOG_FORWARD`（`xiao-esp32s3-sense-audiobff` 变体默认打开）后，
盒子会把日志用 UDP 广播发到局域网的 **51515** 端口。电脑和盒子连在同一个 Wi-Fi 里就能收到：

```sh
python3 xiaozhi_monitor.py --wifi --levels
python3 xiaozhi_monitor.py --wifi --device 1A2B    # 家里有多台盒子时只看一台
python3 xiaozhi_monitor.py --wifi --port 51515     # 固件改过端口时
python3 xiaozhi_monitor.py --wifi --raw            # 原始日志
```

- 设备号是盒子 Wi-Fi MAC 地址的后 4 位，第一次收到时会显示
  `📡 收到设备 1A2B 的日志`。
- 盒子开机到连上 Wi-Fi 之前的日志会先存在盒子里（16 KB），连上以后一次补发，
  所以开机过程也能看到。看到 `🔄 重启: 设备 1A2B 重新开机` 说明盒子重启过。
- Wi-Fi 模式不会让盒子重启，可以和 USB 模式同时开。
- Wi-Fi 断开时盒子只缓存不报错，重新连上后补发；缓存满了会丢掉最早的日志，
  并显示一条 `bytes dropped`。
- 收不到时检查：电脑和盒子是不是同一个网络（访客网络、路由器的“AP 隔离”会挡住广播）；
  macOS 第一次运行如果弹出“允许接受传入网络连接”，要点允许。

### 能看到和看不到的

- 能看到：所有 `ESP_LOGx` 日志，也就是 USB 模式里除了芯片 ROM 打印以外的全部内容。
- 看不到：芯片刚上电时 ROM 打印的 `rst:` 行，和 `app_main` 之前的启动日志
  （这些不经过日志系统）。重启改用设备序号判断。
- 崩溃（💥）时盒子来不及把最后几行发出去，要看完整的崩溃信息还得插 USB。

## 隐私

- 日志只广播到盒子所在的子网，IP TTL 是 1，不会经过路由器发到外网。
  同一个 Wi-Fi 里的任何设备都能收到这些日志。
- 发出去之前，盒子会把当前 Wi-Fi 的名称和密码，以及日志里所有
  “SSID / Password / Found AP” 之类字段后面的值替换成 `***`。USB 串口的输出不打码。
- 不想广播时，编译固件时关掉 `CONFIG_WIFI_LOG_FORWARD`。

## 旧路径

`~/Documents/kids-ai-box-tools/xiaozhi_monitor.py` 是这个脚本的一份拷贝，
用法完全一样。更新脚本后把这里的文件复制过去即可：

```sh
cp tools/jarvis-monitor/xiaozhi_monitor.py ~/Documents/kids-ai-box-tools/xiaozhi_monitor.py
```
