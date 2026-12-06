# 离馆阅览桌

## 网页和接口

馆台的发行查阅页提供离馆件下载。`GET /api/releases/{release_id}/portable` 返回对应固定发行的 UTF-8 JSON，未知发行返回 404。下载旧发行仍得到当时的节序、正文和出处。

桌端使用独立的工作库和正文柜。桌号 D 及三槽的启动示例如下。馆台和桌端的数据库各用自己的路径。复制下载件后可以关掉馆台，仅打开桌端网页办理。`--desk-id`、`--cabinet`、`--slots` 是本功能新增的启动参数，原启动方式继续用于馆台。

```sh
python3 -B -m app.release.server --database desk.sqlite3 --port 8001 --desk-id D --cabinet cabinet.sqlite3 --slots 3
```

`GET /desks/{desk_id}` 显示换展及开程入口。桌员可粘贴下载的 JSON 办理，沿原网页继续读程和复阅回执。`POST /api/desks/{desk_id}/load` 接收整个离馆件。装齐返回 200，失答待续装返回 202。同件重投时 JSON 的缩进和对象键序不影响判定。曾受理的发行号与不同离馆件冲突，以及已有待续装件时改投别件，返回 409。

桌端沿用 `POST /api/reading`，请求示例为 `{"desk_id":"D","release_id":41}`。成功沿用 201 和原进度格式。已知桌的所见发行号即使还未导入，也按开程资格判为 409。后续链接与 JSON 的进度、确认、复领沿用原路径和字段。确认重放提交相同读程、发行、节位及办理号。同号改参沿用 409。

## 离馆件格式

顶层字段为 `release_id`、`exhibit_id` 和有序非空的 `sections`。每节的字段与固定发行的节记录相同，节号在件内唯一，正文非空且保留全部字符，区间按馆内原码点规则。出处使用原 `interview_id`、`revision`、`segment_id`，保留顺序。桌端接收馆员携带的固定件，无需另取馆内原稿。本桌柜外的持久业务存储不得存入节文副本，工作人员保管的下载件和馆内原档照常保留。

## 三槽演练

可直接向空桌投递下面两份合成件，也可用同样的正文和出处在馆台签发、下载后演练。

```json
{"release_id":41,"exhibit_id":"ferry","sections":[
  {"section_id":"a","title":"桥边","body":"旧栈桥","start":0,"end":3,"citations":[{"interview_id":"H-old","revision":1,"segment_id":"a"}]},
  {"section_id":"b","title":"潮声","body":"候潮时","start":5,"end":8,"citations":[{"interview_id":"H-old","revision":1,"segment_id":"b"}]},
  {"section_id":"c","title":"夜灯","body":"船灯亮","start":10,"end":13,"citations":[{"interview_id":"H-old","revision":1,"segment_id":"c"}]}
]}
```

```json
{"release_id":42,"exhibit_id":"ferry","sections":[
  {"section_id":"c2","title":"灯火","body":"船灯亮","start":0,"end":3,"citations":[{"interview_id":"H-new","revision":1,"segment_id":"c2"}]},
  {"section_id":"d","title":"航线","body":"新航线","start":5,"end":8,"citations":[{"interview_id":"H-new","revision":1,"segment_id":"d"}]},
  {"section_id":"e","title":"末班","body":"末班船","start":10,"end":13,"citations":[{"interview_id":"H-new","revision":1,"segment_id":"e"}]}
]}
```

在 41 号开一程，读完 a 后投 42 号应返回 409，41 号仍可新开程。另用空柜、空工作库装入 41 号，只开一程并读完 a、b，保留 c 未读。在投 42 号前用下列命令让下一次实槽替换写成却失答。

```sh
python3 -B -m app.release.body_cabinet arm cabinet.sqlite3 3 after
```

重开桌端，页面呈待续装。旧开程表单返回 409，原读程仍呈 c 和 H-old 的出处。重投 42 号装齐后，从新版开程看到 c2 和 H-new 的出处。查询或重投 a 的原办理仍给出原回执。另用一套同样装有 41 号且仅剩 c 未读的桌，交错提交两份网页表单。若新的 41 号读程先成立，42 号应因超容拒办。若 42 号已受理，保存的 41 号旧表单不得办成。

## 正文柜端口

`BodyCabinet(path, capacity)` 可用作上下文管理器，槽号从 0 起。`list_slots()` 按槽序返回正文，`read(slot)` 读一槽，空槽返回 `None`。`replace(slot, body)` 替换整槽。一次性中断可用 `arm_interruption("before")` 或 `arm_interruption("after")` 设定，两者均抛出相同的 `CabinetInterrupted`，分别对应旧文仍在与新文已落柜。实例在创建它的线程中使用，连接关闭后可按原路径重开。夹具的自测使用 `python3 -B -m app.release.body_cabinet check`。
