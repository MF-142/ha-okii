# 小天才手表 (OKII) for Home Assistant

HA 直连小天才（OKII）服务器读取儿童手表定位、电量与在线状态，无需手机 App 常驻。

本仓库是 `tellok/ha-okii` 的维护 fork，修复了安装说明、实体唯一标识、多手表服务调用、共享会话与位置缓存等问题，并按 AGPL-3.0-only 补齐许可证、翻译与 HACS 结构。

## 安装

1. HACS → 集成 → 右上角「自定义仓库」→ 填入 `https://github.com/MF-142/ha-okii` → 类别选择「集成」
2. 下载并安装「小天才手表 (OKII)」，重启 HA
3. 设置 → 设备与服务 → 添加集成 → 搜索「小天才手表 (OKII)」

详见 [README.md](README.md) 的参数说明与实体清单。
