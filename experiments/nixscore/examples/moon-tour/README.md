# 欢迎来到月面旅行团 · Moon Tour

这是东方 Project 的非官方二次创作。随附的八小节工程无需外部 MIDI 或音色库。加载和导出方法见[用户手册](../../../../docs/manual.md)。

[工程入口](project.nix)组合了[Nix 乐谱](score.nix)和[配器](voice.nix)。乐谱按声部组织重复乐句与变奏，[事件映射](events.nix)保留原轨和消息序号，兼容旧编辑会话。片段取自 4/4 拍 MIDI 的第 29–36 小节（从 0 编号），即原谱第 116 拍起的 32 拍。九轨共 839 个音，末小节主旋律落在升 F。详见[工程说明与专用转换器](../../../../docs/manual/moon-tour.md)。

## 曲目来源与使用

- 原曲《月面ツアーへようこそ》由 ZUN（上海爱丽丝幻乐团）作曲、编曲，收录于[《大空魔術 ～ Magical Astronomy》](https://www16.big.or.jp/~zun/html/mcdtop.html)。
- MIDI 制作人 KR. Palto47 在 [YouTube 发布页](https://www.youtube.com/watch?v=O_ue5kcYJtE)说明 “You can do anything with my midi files without any limitations.”
- NixSynth 从该版本的 MIDI 截取片段，将起点移至第 0 拍，保留每个音的力度与起音时的表情值，用合成乐器重新配器。仓库不含完整 MIDI、原版录音或采样。
- 软件代码采用 [GPL v3](../../../../LICENSE)。原曲及其在 `score.nix` 中的改编谱面单独列明来源，不适用软件许可证。分享改编时请遵守[东方 Project 二次创作指南](https://touhou-project.news/guideline/)，标明二次创作身份及来源。
