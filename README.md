# AivisSpeech 自动语音插件

自动为 AstrBot 的文字回复生成语音消息，基于 AivisSpeech API。

## 功能特性

- 🎤 **自动语音**：机器人回复文字后自动生成并发送语音
- 🎲 **多声线切换**：支持 4 个声线随机选择（まお/コハク/凛音エル/天深シノ）
- ⚙️ **灵活配置**：可控制私聊/群聊开关、文本长度限制等
- 🔧 **手动测试**：支持 `/aivis` 命令手动测试语音生成

## 使用方法

### 命令

| 命令 | 说明 |
|------|------|
| `/aivis <文本>` | 手动测试语音生成 |
| `/aivis_status` | 查看插件状态和声线列表 |
| `/aivis_on` | 开启自动语音 |
| `/aivis_off` | 关闭自动语音 |

### 自动模式

插件启用后，机器人的每条文字回复都会自动生成语音并追加发送。

## 配置项

在 AstrBot WebUI 的插件配置页面可以修改：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `api.base_url` | `http://192.168.1.162:10101` | AivisSpeech API 地址 |
| `api.timeout` | `15` | 请求超时时间（秒） |
| `auto_tts` | `true` | 是否开启自动语音 |
| `private_chat` | `true` | 私聊是否生成语音 |
| `group_chat` | `true` | 群聊是否生成语音 |
| `random_speaker` | `true` | 是否随机选择声线 |
| `max_text_length` | `300` | 最大文本长度（超过则跳过） |
| `exclude_commands` | `["/esj", "/tts", "/hapi"]` | 排除的命令前缀 |
| `speakers` | 4个默认声线 | 声线列表配置 |

### 声线配置格式

```yaml
speakers:
  - name: "まお"
    speaker_id: 888753762
    style: "あまあま"
  - name: "コハク"
    speaker_id: 1878365377
    style: "あまあま"
```

## 依赖

- AivisSpeech API 服务（VOICEVOX Engine 兼容）
- httpx（AstrBot 自带）

## 安装

1. 将插件文件夹放入 `data/plugins/` 目录
2. 在 AstrBot WebUI 中重载插件或重启 AstrBot
3. 确保 AivisSpeech 服务正在运行
4. 使用 `/aivis_status` 检查连接状态
