# 成都自来水账单 · Home Assistant OS

一个应用，包含本地识别服务和水费集成。安装后可在 HA 中查看上期水费、账单月、用水量、水表读数、预付余额、欠费和历史明细。默认每 24 小时查询一次。此社区项目与供水公司无隶属关系，不提供缴费或代扣。

**适用环境**　x86-64（amd64）的 Home Assistant OS，可运行在虚拟机里。暂不支持 ARM、树莓派或单独的 Home Assistant Container。首次构建需要能下载 Docker Hub、GHCR、Debian 和 PyPI 的依赖。请先备份 HA。

## 安装

[![在 Home Assistant 中添加应用仓库](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fwjzmm%2Fha-cdwater-app)

1. 点击上方按钮，在自己的 HA 中确认添加仓库。也可以打开「设置 → 应用 → 安装应用」，在应用商店的「仓库」中粘贴下方地址。新系统请先等 Supervisor 更新完成。
2. 找到 **成都自来水 · 社区应用** 下的 **成都自来水账单**，点击「安装」。安装完成后点击「启动」，保留开机启动。首次安装会在 HA 主机上构建镜像，耗时取决于网络和硬件。若提示「应用安装失败」或 `An unknown error occurred`，先看[如何定位下载问题](cdwater/DOCS.md#安装失败时先看-supervisor-日志)。
3. 在应用日志中看到「成都自来水集成已安装」且应用保持运行后，选择方便的时间重启一次 **Home Assistant Core**。应用不会主动重启 HA。
4. 点击下方按钮，或打开「设置 → 设备与服务 → 添加集成」搜索 **Chengdu Water**。输入自己有权查询的 **9 位水费用户号**，其余用默认值。首次同步后请和[供水公司账单](https://www.cdwater.com.cn/htm/waterbill.html)核对。

```text
https://github.com/wjzmm/ha-cdwater-app
```

[![向 Home Assistant 添加成都自来水集成](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cdwater)

## 安装前必读

- 应用需要以可写方式挂载 HA 配置目录。安装程序只在 `custom_components` 下创建暂存目录和 `cdwater` 集成，缺少父目录时会创建它。只在你信任此仓库的情况下授权。
- 如果已有其他版本的 `cdwater`，应用会保留文件并停止安装。已在用旧版的家庭可继续使用旧版，无需重复安装。请先阅读[迁移和卸载说明](cdwater/DOCS.md)。
- 运行中的识别服务使用非特权用户，不发布局域网端口。配置目录的可写挂载仍然存在。安装时生成的内部密钥、户号、HA 历史和备份均需妥善保护。提交问题时请勿上传这些内容。
- HA 会保存用户号并向供水方查询账单。仅处理本人获授权的账单，请遵守供水方的服务条款。网站改版、服务不可用或识别失败会影响同步。查询失败不能作为没有欠费的依据。

## 维护

### 0.4.0 验证范围

在独立的 amd64 HAOS 18.4、Supervisor 2026.12.4、Core 2026.12.3 环境中，通过公开仓库完成了商店安装、首次启动、重启 Core、搜索集成和中文表单校验。首次尝试受 Docker Hub 连接超时影响，补齐同版本的 Docker 官方构建工具缓存后安装成功。此版本仍需要本机构建，请提前检查网络条件。

核对了应用重启后原有文件和内部连接信息保持不变，内部服务能识别本地生成的普通测试图片。传感器使用模拟账单验证，未使用实际户号，也未验证供水方网站的在线查询。

### 相关链接

[使用与故障排查](cdwater/DOCS.md) · [更新记录](cdwater/CHANGELOG.md) · [许可证](LICENSE)

集成和配套服务基于 [sunrise0-li/ha-cdwater 0.3.0](https://github.com/sunrise0-li/ha-cdwater/tree/530b14e60f97b76a756985805f00e1467dec39dd)，保留原 MIT 许可。模型及第三方依赖在构建时从各自软件源下载，适用各自的许可证。

开发者可运行 `python3 -B -m unittest discover -s tests -v`。在 Linux amd64 Docker 环境还可运行 `bash tests/smoke.sh`。容器测试使用临时卷及关闭外部网络的运行环境，不查询真实账户。

### 离线回归测试

在已准备好官方 amd64 Core 镜像的 Linux 开发机上，从仓库根目录运行下列命令。请勿把实际 HA 配置目录挂载到测试容器。测试不使用真实户号或外部网络。

```sh
docker run --rm -i --network none --pull never \
  --mount "type=bind,source=$PWD/cdwater/integration,target=/bundle,readonly" \
  --entrypoint python ghcr.io/home-assistant/qemux86-64-homeassistant:2026.12.3 \
  -B -u - < tests/offline_flow.py
```

这个测试在临时目录中启动 Core，以两期模拟账单检查表单校验、去重、七个传感器、历史明细、间隔调整、重载和移除。它不验证供水方网页、真实账单查询或图片识别结果。
