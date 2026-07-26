# 协作说明

## 推荐流程

1. 从 `main` 拉取最新代码。
2. 每项工作建立独立分支，例如 `feature/gf3-preprocess`、`fix/projection`、`docs/deployment`。
3. 只提交源码、配置样例和小型测试代码，不提交真实遥感影像与成果。
4. 提交合并请求（Pull Request），说明改动、验证方法和可能影响。
5. 至少由一名成员审查并通过测试后合并到 `main`。

## 提交前检查

- 前端：`npm run build`
- 测试：`npm test`
- Python：`python backend/test_api.py`
- 确认 `git status` 中没有 `.env`、影像、任务缓存或输出成果。

## 分工建议

- 遥感算法：预处理、水体阈值、差集与后处理。
- 后端服务：任务队列、文件管理、进度和异常处理。
- 前端地图：多景上传、过程展示、成果预览与下载。
- 测试与文档：典型数据验证、精度评估和部署说明。
