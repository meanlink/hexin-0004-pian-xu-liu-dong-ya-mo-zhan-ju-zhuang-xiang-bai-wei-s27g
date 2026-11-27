# 片序 · 流动牙模展具装箱摆位

北枝牙科教育巡讲组用这张工艺记录把教学复制件登记、泡棉托槽装填和巡讲场次交接串在一起。

## 场景

六人教具小组把合成教学复制件送到各职业学校。过去用纸质尺寸单选泡棉槽，遇到相近尺寸靠反复试塞，左右方向易混，异地拆箱后也常忘记更新空位。上游由测绘人员提交四道卡尺读数和净重。本应用完成台账、比对和占槽。下游接箱员按去向、场次和封签逐件交接。

| 角色 | 主要页面 | 权限和动作 |
|---|---|---|
| 查阅 | 目录、切面、封签、复测校正 | 查尺寸、当前箱位、校正批次及接箱单 |
| 操作员 | 目录、形态比对、复测校正 | 登记复制件、触发模型、占槽、建复测批次并补录读数 |
| 负责人 | 切面、封签交接 | 所有操作员权限，登记托槽、封箱及拆箱 |

## 卡尺换档后的复测校正

卡尺换档发现一批教具量小了，按下列口径处置：

1. 操作员在「复测校正」页新建复测批次，逐件补录四道卡尺复测读数（不录净重，净重照旧）。
2. 同批至少三件复测后，四道尺寸分别取「复测读数 − 原读数」的中位数作为整批校正量；目录与比对自动改用「原读数 + 中位校正量」的有效读数。
3. 批次满三件前处于待生效，期间这批复制件暂停形态比对、装填和封箱；处在待生效批次中的复制件也不进入 PCA 训练集。
4. 同一件再次补录时，旧复测读数作废留痕（superseded）并立即重算整批校正；有效复测件掉回三件以下时批次回退待生效。新批次生效后，旧批次对这批复制件的校正自然失效。
5. 已生效批次拒收迟到的旧复测结果，需另开批次；已经办成（已封箱）的复制件照常交接，不再受理复测或改槽。
6. 校正生效时用新读数重验所有待封签：余量不足仍占原槽、不释放槽位，封签页逐尺寸标出卡住的切面，换到合适托槽后才可封箱。复测补录与封箱在各自事务里以行锁串行，并发提交时已封箱的结果以封箱为准。

## 09:00 讲座前后

1. 08:15 检查 `carton-a-dimensions.csv` 中的教具 E-12，左弓跨度 52 mm、深 39 mm。
2. 08:18 调出讲具箱 A。L-A2 被 E-14 占用，L-A3 的弓宽只有 52 mm。
3. 08:21 以五件左弓教具拟合两个主成分，确认 E-12 的残差和托槽排序。
4. 08:24 将 E-12 放入 L-A1，关联「北枝流动讲座 09:00」并登记装填签。
5. 08:26 拒绝把 E-13 重复装入 L-A1，值班人核对件号和槽码后封箱。
6. 10:45 报收场，负责人确认拆箱。交接单保留上次箱位 L-A1。
7. 10:50 操作员在 L-A1 暂装 E-13，箱位台账同步显示新占槽。

## 运行

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

网页 http://127.0.0.1:18343 ，FastAPI 文档 http://127.0.0.1:19343/docs ，MySQL 宿主端口 17843。默认启用 demo seed，直接登录。

| 角色 | 邮箱 | 演示密码 |
|---|---|---|
| 查阅 | viewer@demo.test | Demo2026! |
| 操作员 | operator@demo.test | Demo2026! |
| 负责人 | admin@demo.test | Demo2026! |

| 层 | 技术 |
|---|---|
| 浏览器 | HTML、CSS、ES modules |
| API | FastAPI、PyMySQL、JWT |
| 计算 | Python 3.11、NumPy、scikit-learn |
| 持久化 | MySQL 8、Redis 7 |
| 代理 | Nginx |

服务为 frontend、backend、worker、db 和 redis。三类命名卷分别保存 MySQL、Redis、共享产物。使用 `docker compose down` 可停栈并保留卷。移除演示数据时增加 `-v`。本地开发可编辑 `backend/castfit/` 和 `frontend/pages/`，随后运行 `docker compose up -d --build`，用 `docker compose logs -f backend worker` 观察请求。环境变量及默认端口见 `.env.example`，`SEED_DEMO=false` 可关闭演示 seed，`JWT_SECRET`、`DEMO_PASSWORD`、`DB_PASSWORD` 管理本地凭据。Redis 记录计算状态 24 小时。

## 计算与数据

训练取当前方向、按编号排序的测绘记录，以四个几何尺寸和净重标准化，完整 SVD 拟合 2 个主成分。托槽目标向量用切面净空减缓冲和 80% 承重表示。在同一空间取欧氏距离，重建残差为标准化五维的 RMSE。少于四件同向训练件或矩阵秩小于 2 即中止。尺寸、承重、方向及槽位占用由后端重新校验。演示数据和排序逐次可复现，适用范围是合成教具摆位。

- `backend/migrations/` 保存业务表和外键（`003_recalibration.sql` 为复测批次与读数留痕表），`backend/castfit/` 保存量测、PCA、目录、复测校正和封签逻辑。
- `frontend/cast-api.js` 封装 API，`frontend/pages/` 按测绘、复测校正、切面、比对和交接组织。
- 角色和任务枚举见 `backend/infra/roles.py`、`frontend/session.js`。方向和封签状态见 `backend/castfit/geometry.py`、`backend/migrations/`、`backend/castfit/seals.py`、`frontend/fixtures.js`。
- `tests/test_recalibration.py` 只用标准库（`python3 -I tests/test_recalibration.py`）以内存假库验证中位数校正、补录作废、暂停门禁和待封签重验规则。

MIT，见 LICENSE。
