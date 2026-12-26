# 小天才手表 (OKII) for Home Assistant

小天才（OKII / `com.xtc.watch`）儿童手表的 Home Assistant 集成。HA **直连 OKII 服务器**拉取定位与状态，全程不依赖手机 App。

本仓库是 [tellok/ha-okii](https://github.com/tellok/ha-okii) 的维护 fork（v0.1.4），修复了安装说明、实体唯一标识、多手表服务调用、共享会话、设备档案缺失与位置缓存等问题，并补齐了 AGPL-3.0-only 许可、翻译与 HACS 结构。

## 安装

**推荐：HACS 自定义仓库**

1. HACS → 集成 → 右上角「自定义仓库」→ 填入 `https://github.com/MF-142/ha-okii` → 类别选「集成」
2. 下载并安装「小天才手表 (OKII)」，重启 HA
3. 「设置 → 设备与服务 → 添加集成」搜「小天才手表 (OKII)」

**手动安装**

```sh
cd <ha配置目录>/custom_components
git clone https://github.com/MF-142/ha-okii.git
cp -r ha-okii/custom_components/okii ./okii
```

> 注意：不要把仓库直接 clone 成 `custom_components/okii`。仓库根目录不是集成目录，集成位于 `custom_components/okii/`。

重启 HA 后添加集成。

## 添加账户 / 手表

- 每只手表建一个配置条目；**同一账号下多只手表、或多个账号，分别添加一次即可**。
- 提交时会真实请求一次定位和手表档案做校验；拿不到手表出厂序列号 `serial` 时会拒绝创建，避免注册出错误设备。
- 以出厂序列号 `serial` 作为唯一标识去重，重复添加同一只手表会被拦下；换绑/重新登录导致 `watchId` 变化时，HA 里仍是同一台设备。
- token 失效时集成会提示重新授权（reauth），不用删了重加；token 输入框为密码框，表单不会明文回显。

| 参数 | 含义 |
|---|---|
| `watch_id` | 手表 watchId |
| `account_id` | 账号 accountId |
| `auth_id` | 鉴权 authId |
| `device_id` / `mac` / `machine_id` / `n_device_id` | 手机端设备指纹（请求体用） |
| `regist_id` | registId |
| `token` | 登录 token（JSON 字符串） |
| `device_name` | 可选，留空则用 App 里手表昵称 |
| `app_device_name` | 可选，请求头 Device-Name（手机型号，默认 `google-Pixel+4a`） |
| `scan_interval` | 常规读取位置和状态的间隔（默认 60 秒，可在「配置」里改） |

加密/签名密钥为 App 内置固定值，已随代码内置，无需填写。

## 设备与实体

启动时请求 `/watchaccount/id/{watchId}` 拉取手表档案，注册成一台 HA 设备（型号、固件版本、序列号来自 App 真实数据），所有实体都归到这台设备下。若档案暂时拉取失败，集成会让 HA 稍后重试，而**不会**用 `watchId` 冒充序列号注册设备。

**设备与实体唯一身份均为出厂序列号 `serial`**：`identifiers = {(okii, serial)}`，config flow 和各平台实体的 `unique_id` 都以 serial 为前缀。从上游 `tellok/ha-okii` 升级时会自动迁移原有 `unique_id`，**不改 `entity_id`**，已有仪表盘与自动化引用不受影响。

实体 id 前缀固定为 serial 的 slug（例如序列号 `ABC12DEF3GH` → `sensor.abc12def3gh_dian_liang`）。

| 实体 | 说明 |
|---|---|
| `device_tracker.<设备名>` | 位置（已从 BD-09 转 WGS84），属性 `last_seen` 为采样时间，附带周边 WiFi 指纹 |
| `sensor.<设备名>_dian_liang` | 电量百分比（来自 `leftState` 的 `extra.batteryLevel`） |
| `sensor.<设备名>_she_bei_xin_xi` | 设备档案（型号/固件/序列号/IMEI/手表号等诊断信息） |
| `binary_sensor.<设备名>_shi_fou_zai_yun_dong` | 是否在运动 |
| `binary_sensor.<设备名>_zai_xian` | 是否在线 |
| `binary_sensor.<设备名>_di_dian_liang` | 是否低电量 |
| `button.<设备名>_shua_xin_ding_wei` | 请求手表采样并上报位置（对应 App 定位页的「更新」） |
| `button.<设备名>_xiang_ling_zhao_shou_biao` | 让手表响铃（App「找手表」） |
| `button.<设备名>_ting_zhi_xiang_ling` | 停止响铃 |
| `number.<设备名>_zhu_dong_ding_wei_jian_ge` | 主动定位间隔，默认 1200 秒，范围 60–86400 秒 |

> 设备档案传感器包含 IMEI、手表号、生日等个人信息，在共享 HA 实例中可按需隐藏该实体。

**服务 `okii.refresh`**：立即重新拉取云端位置和状态。不传参数时刷新全部已加载的手表；可选 `entry_id` 或 `device_id` 只刷新指定手表，解决多手表时只刷新最后一只的问题。

每只手表按自己的「主动定位间隔」定时下发定位请求。修改数值后立即按新间隔重新计时，配置随设备保存。按钮和定时请求都会跟进查询结果，收到新采样就写入定位实体；手表未及时上报或本次接口未返回新坐标时，实体保留最近一次的位置和 `last_seen`。

## 服务端接口与加密（逆向记录）

- **nonce**：每请求 8 字节随机 → 16 位 hex 字符串（ASCII），同时用于签名后缀、`Eebbk-Key` 的 RSA 明文、请求/响应 AES 密钥。
- **请求体**：`Base-Request-Param` = `AES-128-ECB(nonce ASCII) + PKCS7` of 公共 body。
- **POST 接口**额外把请求体单独加密：`AES(nonce, gzip(请求body))`。
- **`Eebbk-Key`**：`RSA-512(PKCS#1v1.5, nonce ASCII)`，公钥为 App 内置 512 位 DER。
- **响应**：`AES-128-ECB(nonce ASCII) + PKCS7 + gzip`。
- **签名**：
  - GET：`MD5(base_url + 公共body + nonce)` 大写
  - POST：`MD5(base_url + 公共body + 请求body + nonce)` 大写
- **坐标**：接口返回 BD-09，`bd09 → gcj02 → wgs84` 两步 + 迭代。

用到的端点：

| 用途 | 方法与路径 |
|---|---|
| 读取最近一次定位 | `GET location.watch.okii.com/location/{watchId}` |
| 请求手表上报定位 | `POST api.watch.okii.com/sensor-data-fusion-service/realTimeData/subMultiWatchRealTimeData`，使用 `location-manual` |
| 运动/在线 | `POST api.watch.okii.com/watch-base-state-service/baseState/baseStateGet` |
| 电量百分比 | `POST api.watch.okii.com/watch-base-state-service/baseState/leftState` |
| 手表档案 / RSA 公钥 | `GET watch.okii.com/watchaccount/id/{watchId}`、`GET watch.okii.com/rsa` |
| 响铃 / 停止响铃 | `POST location.watch.okii.com/findwatches/inform` |

## 文档与许可

- [docs/crypto.md](docs/crypto.md) —— 加解密与签名的逆向记录
- [LICENSE](LICENSE) / [NOTICE](NOTICE) —— AGPL-3.0-only、上游致谢与商标/合规声明

本 fork 基于 `tellok/ha-okii`（原仓库未声明许可证）。集成通过复刻官方 App 私有协议与用户自己的手表互通，不提供账号破解或绕过授权；服务端变更可能导致集成失效，使用者需自行遵守服务商条款与适用法律。
