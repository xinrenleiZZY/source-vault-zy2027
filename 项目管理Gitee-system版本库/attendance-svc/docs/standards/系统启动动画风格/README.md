# HCC 系统启动动画 · 风格资产包（V3.6.0）

更新日期：2026-12-04 ｜ 适用代码：HCC 3.6.0 ｜ 维护：IT 技术支持

本目录是「系统风格统一」项目的启动动画资产包，包含两份完整指南、可运行原型、设计文档与 3.6.0 源码快照。

## 阅读顺序

1. 《HCC-系统启动动画完整指南.md》——Web 管理端：登录后首屏五幕/轻量动画、设置页配置、部署与排障。
2. 《HCC-应用启动动画完整指南.md》——管理端托盘应用：启动 splash、托盘菜单、配置、打包下发、排障。
3. `设计文档/`——设计规格（含参数、判定、兜底）与插件分析/改造方案。
4. `可运行原型/`——双击 `hcc-boot-demo.html` 体验 Web 动画；双击 `打开托盘预览.cmd` 体验托盘 splash。

## 目录结构

```
系统启动动画风格/
├─ README.md                         本文件
├─ HCC-系统启动动画完整指南.md         Web 管理端完整指南
├─ HCC-应用启动动画完整指南.md         管理端托盘应用完整指南
├─ assets/                            指南截图（01–05 Web 五幕，06 托盘 splash）
├─ 设计文档/
│  ├─ HCC-启动动画设计方案.md          完整设计规格（v2 + 实现落地）
│  └─ HCC-启动动画改造方案.md          插件分析与两条落地路线
├─ 可运行原型/
│  ├─ hcc-boot-demo.html              单文件离线 Web 动画演示（支持 ?snap=1..5 / ?panel=0）
│  ├─ tray-splash-demo.py             托盘 splash 预览（tkinter，单文件）
│  └─ 打开托盘预览.cmd                 双击运行上面的 Python 预览
└─ 源码快照-3.6.0/
   ├─ server-static-index.html        启动层 + 设置页 DOM + 内联判定
   ├─ server-static-styles.css        boot 视觉/动效 + 设置页样式
   ├─ server-static-app.js            HCCBoot 状态机、设置页读写、404 降级
   ├─ server-api.py                   /api/boot-config 与 GET / 注入
   ├─ server-boot_config.py           服务端配置读写
   ├─ collector-tray_splash.py        托盘 splash 控制器
   ├─ admin_tray.py                   托盘接入/菜单/配置
   └─ tests/                          三个启动动画测试文件
```

## 关键信息速查

- **系统启动动画**：完整五幕约 8.4s / 轻量三幕约 2.5–3s；入口「设置 → 启动动画」；配置存服务端 `data/boot.json`；接口 `GET/POST /api/boot-config`；`?boot=1` 一次性预览。
- **应用启动动画**：520×320 无边框窗口，约 3.2s；托盘菜单「启动动画：每天 / 总是 / 关闭」；配置存 `%LOCALAPPDATA%\HCCAdminTray\config.json` 的 `splash_mode`。
- **版本**：3.6.0（服务端 / 员工端 / 管理端 / profile 默认 / `main.py --version` / 前端 `?v=` 统一）。
- **升级提醒**：服务端 `server/*.py` 打进镜像，改后需 `docker compose up -d --build`；托盘需 `build_release.ps1` 重新打包 zip 才能通过自动更新下发。

## 说明

- 指南为 Markdown 格式，图片使用相对路径 `assets/`，请保持本目录结构，勿单独移动 md 文件。
- `源码快照-3.6.0/` 仅作阅读与迁移参考，实际开发以代码仓库为准。
- 启动动画不包含第三方插件的真人录音、音效与影视风格素材，可安全用于内部系统。