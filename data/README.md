# data/ 说明

本目录用于保存运行时数据，默认**不纳入 Git 仓库**：

- `training_records.csv`：评估系统训练记录；
- `game_records.csv`：游戏对局记录；
- `calibration_profiles.json`：个体化标定档案；
- `game_ui_settings.json`：本机 UI 设置；
- `*_backup_*.csv`：旧表头迁移备份。

这些文件可能包含患者编号、训练数据和本机配置，不应上传到公开仓库。
程序首次运行时会自动创建所需文件；UI 测试和模拟使用临时项目根目录，
不会读写这里的真实数据。

如果要在新机器上演示，请使用自己的测试数据，不要复制患者的真实记录。
