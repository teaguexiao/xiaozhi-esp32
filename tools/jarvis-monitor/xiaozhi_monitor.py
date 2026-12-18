#!/usr/bin/env python3
"""贾维斯盒子实时监视器：读盒子的日志，只显示人能看懂的部分。

用法:  python3 xiaozhi_monitor.py                  # USB 串口，精简模式
       python3 xiaozhi_monitor.py --raw            # 显示全部原始日志
       python3 xiaozhi_monitor.py --levels         # 额外每秒显示麦克风/喇叭电平
       python3 xiaozhi_monitor.py --wifi           # 不插 USB，从局域网 UDP 收日志
       python3 xiaozhi_monitor.py --wifi --device 1A2B   # 只看某一台（MAC 后 4 位）
       python3 xiaozhi_monitor.py --wifi --port 51515    # 端口（默认 51515）
按 Ctrl+C 退出。USB 模式拔掉 USB 后会自动等待重新连上。
注意：USB 模式打开串口时板子会重启一次；监视器开着时不能烧录固件。
     --wifi 模式不会让板子重启，可以和 USB 模式同时开。
"""
import argparse
import glob
import re
import socket
import sys
import time

parser = argparse.ArgumentParser(description="贾维斯盒子实时监视器", add_help=True)
parser.add_argument("--raw", action="store_true", help="显示全部原始日志")
parser.add_argument("--levels", action="store_true", help="每秒显示麦克风电平")
parser.add_argument("--wifi", action="store_true", help="从局域网 UDP 广播收日志（不需要 USB）")
parser.add_argument("--port", type=int, default=51515, help="--wifi 模式的 UDP 端口（默认 51515）")
parser.add_argument("--device", help="--wifi 模式只显示这台设备（MAC 后 4 位，例如 1A2B）")
ARGS = parser.parse_args()

RAW = ARGS.raw
LEVELS = ARGS.levels

C = {
    "dim": "\033[2m", "red": "\033[31m", "green": "\033[32m", "yellow": "\033[33m",
    "blue": "\033[34m", "magenta": "\033[35m", "cyan": "\033[36m", "bold": "\033[1m", "end": "\033[0m",
}


def ts():
    return time.strftime("%H:%M:%S")


def out(color, tag, text):
    print(f"{C['dim']}{ts()}{C['end']} {C[color]}{tag}{C['end']} {text}", flush=True)


STATE_ZH = {
    "idle": "待机", "connecting": "连接中", "listening": "聆听中", "speaking": "说话中",
    "starting": "启动中", "activating": "激活中", "upgrading": "升级中", "wifi_configuring": "配网中",
}

spk_re = re.compile(r"SPK level: in rms ([-\d.inf]+).*?vol (\d+).*?out rms ([-\d.inf]+) peak ([-\d.inf]+).*?~([\d.]+) W")
mic_re = re.compile(r"MIC level \[(\w+)\]: raw rms ([-\d.inf]+)")
state_re = re.compile(r"State: (\w+) -> (\w+)")
ansi_re = re.compile(r"\x1b\[[0-9;]*m")


def handle(line):
    line = ansi_re.sub("", line).rstrip()
    if not line:
        return
    if RAW:
        print(line, flush=True)
        return
    if "Application: >> " in line:
        out("green", "👂 听到:", C["bold"] + line.split(">> ", 1)[1] + C["end"])
    elif "Application: << " in line:
        out("cyan", "🔊 回答:", line.split("<< ", 1)[1])
    elif "Wake word detected" in line and "(state" in line:
        out("magenta", "⚡ 唤醒:", line.split("detected: ", 1)[1].split(" (")[0])
    elif (m := state_re.search(line)):
        out("blue", "• 状态:", f"{STATE_ZH.get(m.group(1), m.group(1))} → {STATE_ZH.get(m.group(2), m.group(2))}")
    elif (m := spk_re.search(line)):
        w = float(m.group(5))
        warn = "  ⚠️ 没有输出" if m.group(3) == "-inf" else ""
        out("yellow", "🔈 喇叭:", f"音量 {m.group(2)}  输出 {m.group(3)} dBFS  峰值 {m.group(4)}  约 {w:.2f} W{warn}")
    elif (m := mic_re.search(line)):
        if LEVELS:
            out("dim", "🎙 麦克风:", f"[{STATE_ZH.get(m.group(1), m.group(1))}] {m.group(2)} dBFS")
    elif "Got IP" in line:
        out("green", "📶 Wi-Fi:", "已连上 " + line.split("Got IP: ", 1)[1])
    elif "Activation done" in line:
        out("green", "✅ 服务器:", "已连上并激活")
    elif "activation code" in line.lower() or "Activation code" in line:
        out("red", "🔑 激活码:", line)
    elif "SKU=" in line:
        out("dim", "🧩 板型:", line.split("SKU=", 1)[1])
    elif line.startswith("rst:"):
        out("red", "🔄 重启:", line)
    elif "Brownout" in line or "brownout" in line:
        out("red", "🪫 掉电:", line)
    elif "Guru Meditation" in line or "abort()" in line or "Backtrace" in line:
        out("red", "💥 崩溃:", line)
    elif line.startswith("E ("):
        out("red", "❌ 错误:", line)


# ---------------------------------------------------------------- USB 串口模式

def find_port():
    ports = sorted(glob.glob("/dev/cu.usbmodem*"))
    return ports[0] if ports else None


def main_serial():
    try:
        import serial
    except ImportError:
        sys.exit("缺少 pyserial：请用 esptool 自带的 python 运行，或先 pip3 install pyserial；"
                 "不插 USB 可以用 --wifi 模式")
    print(f"{C['bold']}贾维斯盒子实时监视器{C['end']}（Ctrl+C 退出；--levels 看电平，--raw 看原始日志，--wifi 走无线）")
    waiting = False
    while True:
        port = find_port()
        if not port:
            if not waiting:
                out("yellow", "⏳", "没找到板子，等待 USB 接上…")
                waiting = True
            time.sleep(1)
            continue
        waiting = False
        try:
            s = serial.Serial()
            s.port, s.baudrate, s.timeout = port, 115200, 0.3
            s.dtr = False
            s.rts = False
            s.open()
            out("green", "🔌", f"已连接 {port}（板子会重启一次）")
            buf = b""
            while True:
                chunk = s.read(4096)
                if chunk:
                    buf += chunk
                    while b"\n" in buf:
                        ln, buf = buf.split(b"\n", 1)
                        handle(ln.decode("utf-8", "replace"))
        except (serial.SerialException, OSError):
            out("yellow", "🔌", "USB 断开了，等待重新连接…")
            time.sleep(1)


# ---------------------------------------------------------------- Wi-Fi 模式
# 固件（CONFIG_WIFI_LOG_FORWARD）把日志以 UDP 广播发到局域网。每个包：
#   第一行  "XZLOG1 <设备号> <序号>"   设备号 = Wi-Fi MAC 后 4 位，序号每次开机从 0 开始
#   其余    原样的日志行（Wi-Fi 名称和密码已在盒子上打码）

def main_wifi():
    want = ARGS.device.upper().replace(":", "")[-4:] if ARGS.device else None
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    sock.bind(("", ARGS.port))
    who = f"只看设备 {want}" if want else "所有设备"
    print(f"{C['bold']}贾维斯盒子实时监视器 · Wi-Fi{C['end']}（UDP 端口 {ARGS.port}，{who}；Ctrl+C 退出）")
    out("yellow", "⏳", "等待盒子的日志…（盒子要和这台电脑在同一个 Wi-Fi 里）")
    last_seq = {}
    partial = {}
    while True:
        data, addr = sock.recvfrom(4096)
        head, _, body = data.partition(b"\n")
        parts = head.decode("ascii", "replace").split()
        if len(parts) != 3 or parts[0] != "XZLOG1":
            continue
        dev, seq = parts[1].upper(), parts[2]
        if want and dev != want:
            continue
        try:
            seq = int(seq)
        except ValueError:
            continue
        prev = last_seq.get(dev)
        if prev is None:
            note = "（开机补发的日志）" if seq == 0 else ""
            out("green", "📡", f"收到设备 {dev} 的日志，来自 {addr[0]}{note}")
        elif seq <= prev:
            if seq == 0:
                out("red", "🔄 重启:", f"设备 {dev} 重新开机，下面是开机补发的日志")
            partial.pop(dev, None)
        elif seq > prev + 1:
            out("yellow", "⚠️", f"设备 {dev} 丢了 {seq - prev - 1} 个日志包")
        last_seq[dev] = seq
        text = partial.pop(dev, "") + body.decode("utf-8", "replace")
        lines = text.split("\n")
        if lines and lines[-1]:
            partial[dev] = lines[-1]  # 超长的一行被拆包，等下一包
        for ln in lines[:-1]:
            handle(ln)


if __name__ == "__main__":
    try:
        main_wifi() if ARGS.wifi else main_serial()
    except KeyboardInterrupt:
        print("\n已退出")
