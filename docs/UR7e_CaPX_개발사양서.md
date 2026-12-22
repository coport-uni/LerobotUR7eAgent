# UR7e code-as-policy(CaP-X) 연동 개발사양서

2026-12-10 작성, 1판. 2026-12-17 갱신: B2, B3, B4, C1, C2 결과와 SAM3 가중치 상태 반영. 2026-12-18 갱신: 작업 영역, C3 결과 반영. 2026-12-22 갱신: 유리병 옮기기(C4) 결과 반영. 관련 issue: #36(개발), #35(사전 조사), #68(C4).
선행 문서: `docs/UR7e_LeRobot_agent_개발사양서.md`(이하 기존 사양서).

## 1. 개요

### 1.1 목적

LLM이 매 turn Python code를 작성하고, 그 code가 인식 함수와 IK 함수를 호출해 UR7e를 움직이는 code-as-policy 방식을 UR7e에 연동한다. 기존 사양서 2부의 agent는 LLM이 tool을 한 번씩 호출했다. 본 사양서는 그 자리에 Inspect Robots의 `capx` policy를 놓고, 같은 Robot class와 안전 장치를 그대로 거치게 한다.

첫 목표 과제는 탁자 위의 작은 물체 하나를 집어 올리는 것이다.

### 1.2 범위

본 사양서는 package 구조, 로봇 쪽 구성 요소, GPU 쪽 인식 server, 안전 장치, 검증 항목과 기록 방법을 정의한다. 다음은 범위 밖이다.

- CaP-X `full` profile(OWL-ViT, SAM2)
- CaP-Agent0 기능(visual differencing, skill library)과 CaP-RL
- 손목 카메라
- 성공한 code를 재사용 가능한 policy file로 확정하는 절차
- 생성 code의 정적 검사(2단계 과제로 남긴다)

### 1.3 전제 조건

| 항목 | 값 | 근거 |
| --- | --- | --- |
| 기존 연동 | `lerobot_robot_ur7e`, `inspect_robots_ur7e` | 기존 사양서 A01-A11, B01-B10, C01-C04 수행 완료 |
| LeRobot, Python | 0.7.0, 3.12 | 기존 사양서와 동일 |
| policy | `inspect-robots-capx` 0.4.0, 수정 없이 사용 | `external/inspect-robots/plugins/`에 포함 |
| depth 카메라 | RealSense D435i 1대, 고정 설치 | 2026-12-10 연결 확인: USB 3.2, color와 정렬 depth 30 fps |
| 외부 카메라 | HikVision `top_left`, `top_right`, `top_mid` | 기존 사양서 2.5 |
| GPU | RTX 3090 24 GB, driver 591.59, CUDA 13.1 | 2026-12-10 SSH 접속 확인 |
| GPU 실행 환경 | Ubuntu 22.04 container, Python 3.10.12, Docker 없음, `/workspace`만 재시작 후 유지 | 2026-12-10 확인, 운영자 설명 |
| GPU service 포트 | 17042, 17044, 17046, 17048 | 2026-12-10 임시 listener로 로봇 쪽에서 접속 확인 |
| SAM3 가중치 | Hugging Face gated, 접근 승인됨 | 2026-12-10 처음에는 download 403, 승인 뒤 B2에서 download와 load 확인(첫 load 132.9 s, 3.36 GiB) |
| LLM | Claude, 기존 `ANTHROPIC_API_KEY` | 기존 사양서 3.5 |

접속 주소, 비밀번호, token은 gitignore된 `.env`에만 둔다.

### 1.4 용어

| 용어 | 정의 |
| --- | --- |
| code-as-policy | LLM이 로봇 제어 code를 직접 작성하고 그 code를 실행해 로봇을 움직이는 방식 |
| `capx` | Inspect Robots의 code-as-policy policy. LLM의 Python을 trial 동안 유지되는 namespace에서 `exec`로 실행한다 |
| helper | 생성 code가 호출할 수 있는 함수. `segment`, `plan_grasp`, `solve_ik`, `move_to_joints`, `open_gripper`, `close_gripper` |
| SAM3 | 문장으로 지정한 물체의 mask를 내는 분할 모델 |
| Contact-GraspNet | depth point cloud에서 파지 자세 후보를 내는 모델 |
| eye-to-hand | 카메라를 로봇 밖에 고정하고 로봇 base와의 변환을 구하는 배치 |
| extrinsics | 카메라 좌표를 로봇 base 좌표로 옮기는 4x4 변환 |
| ChArUco | 체커보드와 ArUco marker를 합친 calibration board |
| 50 mm 상자 | 시작 자세의 TCP를 중심으로 x, y, z 각각 ±50 mm인 영역 |

### 1.5 진행 순서

세 track으로 나눈다. track A는 로봇 쪽, track B는 GPU 쪽, track C는 둘을 합친 실물 확인이다.

```
A0 → (A1, A2, A3, A5) ∥ (B1, B2) → A4, B3 → C1 → B4, C2 → C3
```

- track A와 B는 동시에 진행하고, 하드웨어 준비(6장)를 기다리지 않는다.
- C1은 A4와 B2가 끝나야 한다. B2의 모델 load는 SAM3 접근 승인이 필요하다.
- C1이 LLM이 작성한 code가 실물 로봇을 처음 움직이는 구간이다.
- 본 사양서의 항목 번호(A0-A6, B1-B4, C1-C3)는 기존 사양서의 검증 번호(A01-A11, B01-B10, C01-C04)와 다른 것이다. 기록 folder에는 `capx_`를 붙여 구분한다(5.1).

## 2. 구성

### 2.1 저장소 구조

모든 code를 이 저장소에 둔다.

```
packages/inspect_robots_ur7e_capx/   로봇 쪽 (track A)
perception/                          GPU 쪽 (track B)
  sam3/        환경 정의(pyproject, uv.lock), server wrapper
  graspnet/    환경 정의, server wrapper
  setup.sh     저장소에서 두 환경을 다시 만든다
  start_servers.sh
  README.md
external/cap-x/                      CaP-X, 고정한 submodule (참조용)
docs/calibration/                    board PDF, calibration 결과
docs/verification/<날짜>_capx_<항목>/  기록
```

- `inspect_robots_ur7e_capx`의 embodiment `ur7e_capx`는 `inspect_robots_ur7e`의 `ur7e` embodiment를 복사하지 않고 상속한다(2026-12-10 변경: 한도와 guard를 한 곳에서 관리하기 위해). 기존 `ur7e` embodiment와 그 검증 결과는 건드리지 않는다.
- `lerobot_robot_ur7e`와 URRobotController는 복사하지 않고 의존성으로 쓴다.
- CaP-X code를 고쳐야 하면 submodule이 아니라 `perception/`의 wrapper에서 처리한다.
- 가중치, Hugging Face cache, `uv` 환경, token은 저장소에 넣지 않는다. GPU container에서는 `/workspace` 아래 저장소 밖에 둔다.

### 2.2 실행 구조

```
로봇 쪽 container                             GPU container (RTX 3090)
-----------------                             ------------------------
inspect-robots --policy capx
  --embodiment ur7e_capx
    | Claude가 작성한 Python, turn마다 exec
    |-- segment(text)   -------- HTTP -----> SAM3 server             :17042
    |-- plan_grasp(mask) ------- HTTP -----> Contact-GraspNet server :17044
    |-- solve_ik(pos, quat) -> UR7e IK server :8116 (로봇 쪽, CPU)
    |-- move_to_joints / open_gripper / close_gripper
    v
  guard: clamp, delta limit, workspace(FK), 50 mm 상자(A4, C1)
    v
  Ur7eFollower (tick당 1 degree, watchdog) -> UR7e
  카메라: RealSense(인식과 LLM 관찰), HikVision(LLM 관찰과 기록)
```

- 한 turn의 인식은 turn 시작 시점의 관측으로 한다. 쌓인 동작은 code가 끝난 뒤 한 묶음으로 실행되고, 결과는 다음 turn에 관측한다.
- LLM에는 선언된 모든 카메라의 image가 매 turn 전달된다. 인식 helper는 `-P camera=`로 지정한 RealSense 한 대만 쓴다.

### 2.3 code 흐름

- 편집과 commit은 로봇 쪽 container에서만 한다. GPU container에는 GitHub 인증 정보를 두지 않는다.
- 검증 전의 `perception/`은 작업 tree를 SSH로 GPU 쪽 clone에 복사해 실행한다. 검증 전에는 commit과 push를 하지 않기 때문이다(CommonCLAUDE.md 5.1).
- 검증 후 commit, push, PR을 하고, GPU 쪽 clone은 `git pull`로 같은 commit에 맞춘다.

## 3. track A: 로봇 쪽 사양

### 3.1 RealSense module (A2)

- color와 depth를 같은 해상도로 받고, depth를 color에 정렬한다. mask의 pixel이 depth의 같은 위치를 가리켜야 한다.
- depth는 meter 단위 `(H, W)` 배열로, intrinsics는 `(3, 3)` 행렬로 제공한다.
- LeRobot 0.7.0의 `RealSenseCamera`에는 정렬과 intrinsics 제공이 없어 새로 만든다. `pyrealsense2`는 LeRobot의 `intelrealsense` extra 범위(2.55.1 이상 2.57 미만)를 따른다.

### 3.2 IK server (A3)

- CaP-X의 `/ik` protocol을 따른다. 요청은 `target_pose_wxyz_xyz`와 `prev_cfg`, 응답은 `joint_positions`다.
- 목표는 Hand-E 끝(TCP, flange에서 0.18 m)의 자세로 해석한다.
- 응답은 **degree**다. `capx`는 IK 결과를 변환 없이 `move_to_joints`에 넘기고, embodiment의 관절 단위가 degree이기 때문이다.
- UR 해석해를 쓴다. 해가 여러 개면 `prev_cfg`(없으면 현재 자세)에 가장 가깝고 workspace 안에 있는 해를 고른다. 해가 없으면 오류를 돌려준다.
- 로봇 쪽 container에서 CPU로 실행한다. 포트는 8116이다.

### 3.3 embodiment `ur7e_capx` (A4)

- 기존 `ur7e`의 action 공간(관절 6개 degree, gripper 0-100)과 안전 장치를 유지한다. `capx`의 `bind()` 조건(`joint_pos`, gripper label, 유한한 범위, 제어 주기)을 만족한다.
- 카메라에 RealSense를 추가한다.
- `Observation.extra`에 `depth`, `intrinsics`, `extrinsics`를 인자 없는 callable로 넣는다. trial 기록에 depth 영상이 쌓이지 않게 하기 위해서다.
- 50 mm 상자 guard를 추가한다. 켜면 TCP가 시작 자세 기준 x, y, z 각각 ±50 mm를 벗어나는 action을 실행 전에 거부한다. A4와 C1에서 켠다.

### 3.4 calibration (A5, C2)

- board: ChArUco 7x5, 사각형 38 mm, marker 28 mm, `DICT_4X4_50`, A4 가로(`docs/calibration/charuco_7x5_38mm_a4.pdf`). 인쇄 후 실측한 사각형 크기를 입력한다.
- board를 Hand-E에 단단히 고정하고 15-25개 자세에서 촬영한다. 평행 이동만이 아니라 여러 축으로 기울인다. 로봇이 멈춘 뒤 촬영한다.
- OpenCV `calibrateRobotWorldHandEye`로 카메라와 base 사이 변환을 구해 `docs/calibration/`에 저장한다.
- 인쇄한 board 실측(2026-12-16): 사각형 7칸 258 mm(칸당 36.86 mm), 5칸 188 mm(칸당 37.60 mm). 100 %로 다시 인쇄해도 맞지 않아 소프트웨어로 보정한다. RealSense 영상에서 board의 homography로 구한 가로/세로 비율 0.982가 자로 잰 0.980과 같아, 가로와 세로가 다르게 줄어든 것이 확인됐다.
- 보정: `detect_board(print_scale=...)`가 PnP 전에 board 점을 가로와 세로로 따로 늘린다. 쓰는 값은 `measured_print_scale = (258/266, 188/190)`이다. 0.65 m 합성 시험에서 board 원점 오차가 보정 없이 23.6 mm, 98 % 한 값으로 9.8 mm, 축별 보정으로 0.1 mm였다. 결과 JSON에 `print_scale_xy`를 함께 저장한다. 다른 인쇄물을 쓰면 두 길이를 다시 잰다.
- C2 결과(2026-12-17, 홀더에 붙인 board, 20개 자세): 위 실측값으로 풀면 hand-eye 잔차가 평균 4.1 mm, 1.27°로 컸다. 20장에서 가로/세로 비를 맞추면 1.0008이라 이 board는 가로와 세로가 같게 줄어든 인쇄물이다. 사용자가 다시 잰 7칸 263 mm(5칸 약 190 mm)에서 `measured_print_scale = (263/266, 263/266)`(칸당 37.57 mm)으로 바꿨고, 잔차 평균 0.87 mm, 최대 2.06 mm, 0.27°, 한 자세씩 뺀 변화 최대 0.88 mm, 0.12°다. 결과는 `docs/calibration/realsense_camera_to_base.json`이고, 렌즈는 base (0.471, -0.515, 0.545) m에 있다. 근거는 `docs/verification/2026-12-17_capx_C2_poses/run_board/`. 위치 확인(2026-12-17): 작업 영역 바닥(TCP z 0.05 m) 때문에 탁자를 짚는 대신, 손가락에 물린 주황 원기둥(지름 35 mm, 손끝 아래 31 mm)을 작업 영역 안 6개 점에 두고 RealSense로 찾은 축과 아래 끝을 FK와 비교했다. 오차 평균 (0.5, -2.6, 2.3) mm, 크기 평균 4.0 mm, 최대 4.8 mm로 C2 기준(평균 5 mm 이내)을 통과했다. 손끝을 직접 보는 방법은 카메라에서 손가락이 Hand-E 몸통 뒤에 가려 쓸 수 없었다. 근거는 `docs/verification/2026-12-17_capx_C2_cylinder/`.
- 고정: `docs/calibration/UR7e_CaPX_보드홀더_설계사양서.md`(2026-12-16, 1판)를 따른다. 판은 297 × 196 mm로, 200 × 200 프린터에 맞게 두 반쪽을 톱니로 잇고 뒤의 이음 막대로 묶는다. 종이는 옆 여백을 누름 띠와 M4 볼트로 고정한다. Hand-E 고무 패드가 블록 폭 40 mm를 최대 힘으로 잡고, 팔은 블록 아래에서 카메라(-y) 쪽으로 나가 판을 받친다. 판은 수직에서 25° 눕히고, 위 끝은 손끝보다 60 mm 위, 몸통에서 20 mm 떨어진다. 볼트 12개, 무게 약 330 g이다. 위치는 calibration이 구하므로 대략이면 되고, 흔들리지 않는 것이 중요하다. C2 동안 그리퍼를 열지 않고, payload를 홀더 무게만큼 바꾼다.
- C2 전 카메라 추정 위치(2026-12-16, 거치대 조정 후): 렌즈는 base 좌표 약 (0.47, -0.49, 0.52) m, 44.9° 아래, 좌우 기울기 1.9°이다. 플랜지에서 손끝까지는 160 mm(실측)로 제어기 TCP(180 mm)보다 20 mm 짧다. 그래서 홈에서 손끝은 base z 약 0.170 m이고, 손끝이 매트 위 약 186 mm이므로 매트 윗면은 base z 약 -0.016 m다(이전 -0.036 m는 손끝을 TCP로 본 값). 홈 자세의 board 중심은 렌즈에서 약 0.444 m에 있고, 사각형 영역이 화면 아래 끝까지 내려오므로 C2 자세는 TCP z 0.20-0.25 m 근처에서 잡는다. 판 아래 끝이 TCP보다 약 98 mm 낮으므로 C2 동안 TCP z를 0.15 m 아래로 내리지 않는다.

### 3.5 LLM용 note (A6)

`prior_learnings` file로 다음을 알린다(C4부터: home 자세에서는 그리퍼가 바로 너머에 선 물체를 가리므로 TCP를 옆으로 옮기고 다음 turn에 인식할 것). 관절 단위는 degree, gripper는 0이 닫힘이고 100이 열림, base 좌표계와 탁자 높이, 위에서 내려 잡는 자세의 quaternion, Contact-GraspNet 자세에 extrinsics를 곱해야 한다는 점, 인식 전에 팔이 시야를 가리지 않게 할 것.

## 4. track B: GPU 쪽 사양

### 4.1 실행 환경 (B1)

- GPU container는 이미 container이므로 그 안에서 container를 다시 돌리지 않는다. 모델별 `uv` 환경으로 직접 실행한다.
- 환경, `uv`가 받는 Python, 저장소 clone, `HF_HOME`을 모두 `/workspace` 아래에 둔다.
- `apt`로 설치한 system package는 재시작하면 사라진다. 필요한 것은 `setup.sh`에 적는다.

### 4.2 인식 server (B2, B3)

| server | 포트 | 요청 | 응답 |
| --- | --- | --- | --- |
| SAM3 | 17042 | `POST /segment`: image, 문장 | mask, box, 점수 |
| Contact-GraspNet(2026-12-18부터 사용 중지) | 17044 | `POST /plan`: depth, intrinsics, mask | 카메라 좌표계 파지 자세, 점수 |

- server code는 CaP-X의 `capx/serving/`을 쓴다. 기본 바인딩이 `127.0.0.1`이므로 로봇 쪽에서 닿도록 바꿔 띄운다.
- 17046과 17048은 예비다.
- B2에서 가장 먼저 확인할 위험: CaP-X는 Python 3.10, `sam3`는 Python 3.12 이상을 요구한다. server마다 환경을 나누는 것으로 대응한다.

### 4.3 재현 (B4)

`setup.sh`는 빈 directory에서 두 환경을 다시 만들고, `start_servers.sh`는 두 server를 띄운다. container 재시작 후 이 두 script만으로 복구되어야 한다.

## 5. 검증 항목과 기록

### 5.1 기록 원칙

모든 항목은 실제 장치에서 수행한다. 카메라를 쓰거나 로봇이 움직이는 항목은 그 과정을 카메라로 기록하고, 로봇이 실제로 움직였는지를 RTDE 값과 카메라 영상 두 가지로 확인한다.

기록은 `docs/verification/<날짜>_capx_<항목>_<설명>/`에 script가 직접 저장하고, `docs/verification/README.md`에 수행 내용과 측정 결과를 한 줄 추가한다.

| 기록 | 내용 | 대상 항목 |
| --- | --- | --- |
| R1 console 출력 | 실행한 명령과 출력 전체. PR의 Testing에 붙인다 | 전 항목 |
| R2 전후 frame | 명령 전과 정지 후, HikVision 3대와 RealSense color를 저장한다 | 로봇이 움직이는 항목 |
| R3 동작 영상 | 동작 구간 전체를 HikVision 3대로 녹화해 나란히 붙인 mp4와 RealSense color mp4. 기존 `verify_agent.py`의 ffmpeg 방식을 쓴다 | 로봇이 움직이는 항목 |
| R4 RTDE 기록 | 관절 값과 TCP 위치의 시간 기록(csv) | 로봇이 움직이는 항목 |
| R5 depth 기록 | 정렬 depth 원본(npy)과 색으로 표시한 image | RealSense를 쓰는 항목 |
| R6 인식 결과 | mask 또는 파지 자세를 image나 point cloud에 겹친 그림, 응답 시간, VRAM | 인식 server 항목 |
| R7 LLM 기록 | 대화 기록, turn별 생성 code와 stdout, stderr, 호출 수와 비용 | `capx` 실행 항목 |

카메라 확인 절차는 기존 사양서 2.7을 따른다.

1. 명령 전에 R2의 frame을 저장하고 R3, R4를 시작한다.
2. 명령을 실행한다.
3. 로봇이 멈춘 뒤 R2의 frame을 다시 저장하고 R3, R4를 끝낸다.
4. 전후 frame에서 로봇이 보이는 영역의 차이로 움직임 여부를 판정한다. 임계값은 기존 A02에서 정한 방식을 쓴다.
5. 저장한 기록을 항목 번호와 함께 보관한다.

- 촬영 중에는 카메라 시야에 사람이 들어가지 않는다. 사람의 움직임이 로봇의 움직임으로 판정될 수 있고, 저장소가 공개이기 때문이다.
- commit 전에 모든 사진과 영상을 직접 보고, 사람, 읽을 수 있는 화면이나 인증 정보가 찍힌 것은 뺀다.
- 영상은 용량을 줄여 저장한다(640x480 기준 배속 또는 낮은 bitrate). 항목당 큰 file이 필요하면 대표 구간만 남기고 그 사실을 README에 적는다.

### 5.2 track A 검증 항목

| 번호 | 시험 내용 | 검증 방법 | 통과 기준 | 로봇 동작 | 기록 |
| --- | --- | --- | --- | --- | --- |
| A0 | 남은 file 정리 PR (RealSense 점검, 사진, board PDF, 본 사양서) | ruff, 문서 수치를 실행 기록과 대조 | ruff 통과, 수치 일치 | 없음 | R1 |
| A1 | package 뼈대, `inspect-robots-capx`와 `pyrealsense2` 설치 | `inspect-robots doctor`, `capx`의 `bind()` 호출 | 점검 전부 통과, `bind()`에서 예외 없음 | 없음(상태 읽기) | R1 |
| A2 | RealSense module | 평면까지의 depth를 줄자 또는 ChArUco 보드의 PnP 거리와 비교(2026-12-10 사용자 결정: 보드 기반), color와 depth를 겹쳐 가장자리 확인, intrinsics를 SDK 값과 비교, frame rate 측정 | 거리 오차 2 % 이내, 가장자리 어긋남 수 pixel 이내, 약 30 fps | 없음 | R1, R5, 겹친 image |
| A3 | IK server | 범위 안 무작위 자세 수천 개의 FK→IK→FK 왕복, 가장 가까운 해 선택, workspace 밖 목표, plugin client로 HTTP 호출 | 위치 오차 0.1 mm 미만, 자세 오차 0.01 degree 미만, 범위 밖 목표 거부 | 없음 | R1 |
| A4 | embodiment와 50 mm 상자 | 상자 밖 명령의 거부 확인(동작 전), 축별 ±50 mm 이동, readback FK로 도달 위치 확인, 이동 전후 depth에서 gripper 이동 거리 측정, IK 목표 도달 확인 | 거부 확인, 도달 오차 2 mm 이내, 카메라가 본 이동 거리 50 ± 5 mm | 있음(50 mm 상자) | R1-R5 |
| A5 | calibration script | 알고 있는 카메라 자세로 board image를 합성해 넣고 복원, noise를 넣은 경우 포함 | noise 없을 때 1 mm, 0.1 degree 이내 | 없음 | R1, 합성 image 예시 |
| A6 | LLM용 note | 문장마다 code와 대조 | 전 문장 일치 | 없음 | R1 |

- A4가 track A의 기준 항목이다. 명령, RTDE 값, 카메라 영상, depth에서 잰 이동 거리 네 가지가 같은 움직임을 가리켜야 통과한다.
- A4의 이동 거리 비교는 extrinsics 없이 크기만 비교한다. depth scale, 정렬, 시각 동기를 calibration 전에 확인하는 것이 목적이다.
- A4 실행 기록(2026-12-10): 사용자 결정으로 현재 자세를 시작 자세로 쓰고, `top_left` stream이 시작되지 않아 나머지 카메라로 진행했다. 관절 공간 보간은 z+에서 경로가 상자 밖(+51.6 mm)으로 휘어 직선 TCP 경로(tick마다 IK)로 바꿨다. depth 이동 거리는 Hand-E 아래쪽 0.10 m만 비교한다(위쪽은 화면 밖으로 잘리고 손목이 섞이기 때문).
- A3과 A5의 시험은 `tests/`에 정식 시험으로 둔다.

### 5.3 track B 검증 항목

| 번호 | 시험 내용 | 검증 방법 | 통과 기준 | 기록 |
| --- | --- | --- | --- | --- |
| B1 | `uv`, Python 3.12, 저장소 clone, `HF_HOME` | version 출력, container 재시작 후 재확인 | 재시작 후에도 도구와 clone 유지 | R1 |
| B2 | SAM3 server(17042) | 가중치 download, 로봇 쪽에서 RealSense frame과 문장으로 `/segment` 호출(직접, 그리고 plugin의 `segment()`로), mask를 겹쳐 눈으로 확인, 응답 시간과 VRAM 측정 | 지정한 물체에 mask, 응답 2 s 이내 | R1, R5, R6, 입력 frame |
| B3 | Contact-GraspNet server(17044) | 저장한 depth, intrinsics, mask로 `/plan` 호출, 파지 자세를 point cloud에 겹쳐 확인 | 물체 위에 점수가 붙은 파지 후보 | R1, R5, R6 |
| B4 | `setup.sh`, `start_servers.sh` | 빈 directory에 설치 후 B2, B3 호출 반복, container 재시작 | 같은 결과, 재시작 후 server 복구 | R1 |

- B2와 B3의 입력 frame은 로봇이 정지한 장면을 RealSense로 찍은 것이다. 로봇은 움직이지 않지만 카메라를 쓰므로 입력과 결과 image를 모두 남긴다.
- B2의 가중치 download와 모델 load는 SAM3 접근 승인 뒤에 수행한다. 환경 준비는 그 전에 할 수 있다.
- B2 실행 기록(2026-12-10): RealSense frame 한 장과 문장 세 개로 로봇 쪽에서 호출했다. 'small bottle' 0.57로 병에, 'robot arm' 0.59로 UR7e에 mask가 붙었고, 'gripper'는 Hand-E가 화면 밖이라 0.00이었다. warm 왕복 1.7-1.8 s로 2 s 기준 안, 첫 load 132.9 s, VRAM 3.36 GiB(최대 4.62 GiB). 근거는 `docs/verification/2026-12-10_capx_B2_sam3/`.
- B4 실행 기록(2026-12-10): 기존 clone을 옮겨 두고 빈 directory에서 `setup.sh`(222 s, cache 있음)와 `start_servers.sh`(211 s)로 다시 설치했다. 같은 B2 frame에서 점수가 같았고(robot arm 0.586, small bottle 0.566), test scene의 `/plan`은 파지 137개가 모두 물체 위였다. 운영자가 container를 재시작한 뒤에도 도구와 환경이 남아 있었고 `start_servers.sh`가 93 s 만에 두 server를 같은 결과로 다시 띄웠다. container를 새로 만드는 경우는 확인하지 않았다. 근거는 `docs/verification/2026-12-10_capx_B4_fresh_install/`.
- B3 실행 기록(2026-12-17, 로봇 정지): 인쇄 물체 두 개를 매트에 두고 RealSense frame 한 장으로 plugin client를 거쳐 SAM3와 Contact-GraspNet을 호출했다. 'orange cylinder'는 SAM3 0.898, 파지 78개가 모두 원기둥 위, 최고 점수 0.226. 'orange cube'는 SAM3 0.891, 파지 12개가 모두 큐브 위, 최고 점수 0.209. 두 문장 모두 다른 물체가 화면에 있어도 맞는 물체를 골랐다. 로봇 쪽에서 잰 SAM3 시간은 5.7 s와 2.3 s로, 원기둥 쪽은 B2의 2 s 기준을 넘었다(원인은 확인하지 않았다). `/plan`은 4.1 s와 1.9 s. 근거는 `docs/verification/2026-12-17_capx_B3_graspnet_cylinder/`, `..._cube/`.

### 5.4 track C 검증 항목

| 번호 | 시험 내용 | 검증 방법 | 통과 기준 | 로봇 동작 | 기록 |
| --- | --- | --- | --- | --- | --- |
| C1 | 50 mm 상자 안의 `capx` 실행 | "gripper를 5 cm 올려" 같은 지시 3-5종을 각각 여러 번 실행, 생성 code와 도달 위치와 다음 turn의 판단 확인 | 지시한 방향과 거리(5 mm 이내), guard 위반 0건, 올바른 종료 | 있음(50 mm 상자) | R1-R5, R7 |
| C2 | 실물 calibration | 재투영 오차, 탁자 위 5-9개 점을 TCP로 짚어 카메라 좌표와 비교, 일부 자세를 빼고 다시 풀어 안정성 확인 | 접촉 오차 평균 5 mm 이내 | 있음(15-25개 자세, 운영자 입회) | R1-R5, 자세별 board 검출 image |
| C3 | 물체 집기 | 물체 위치를 바꿔 10회, 성공은 들어 올려 2 s 유지 | 성공률을 측정한 대로 보고, 실패는 원인별 분류. 목표치는 미리 정하지 않는다 | 있음(운영자 입회) | R1-R7, 시도별 결과표 |
| C4 | 유리병 옮기기 | 갈색 유리병을 꽂힌 마운트에서 빈 마운트로 옮긴다. 목표만 적은 지시, A->B와 B->A 번갈아 모델별 10회 | 두 단계(집기, 꽂기)의 성공률을 측정한 대로 보고, 실패는 원인별 분류. 목표치는 미리 정하지 않는다 | 있음(운영자 입회) | R1-R7, 시도별 결과표 |

- C1이 연동 확인의 기준 항목이다. LLM이 작성한 code, RTDE 값, 카메라 영상이 같은 움직임을 가리켜야 한다.
- C1 실행 기록(2026-12-17, Sonnet 5.5, 사용자 결정으로 지시 4종 x 3회: 3 cm 위, 2 cm 아래, base +x 3 cm, base -y 2 cm와 위 2 cm. 모두 50 mm 상자 안 20 mm 이상 여유): 1차 12회 중 10회 통과. 실패 2회는 모델 쪽 문제로 로봇이 움직이지 않았다(첫 응답이 API의 `content_filter`로 막힘 1회, Python 대신 도구 호출 형식 `<invoke name="python">`을 세 번 연속 써서 `capx`가 멈춤 1회). 사용자 결정으로 LLM 노트에 "Replies" 문장(순수 Python만, 도구 호출 형식 금지, 종료 단어는 단독으로)을 넣고 2차 12회를 다시 했다: 11회 통과. 움직인 회차의 오차는 축별 최대 0.82/0.43/0.63 mm, 평균 0.60 mm이고, 24회 모두 guard 변경과 중단이 없었다. 도구 호출 형식은 52 turn 중 17 turn에서 41 turn 중 10 turn으로, 비용은 약 $2.46에서 $1.12로 줄었다. 2차의 실패 1회도 첫 응답의 `content_filter`(로봇 정지)였다. 첫 실행에서 chunk 직후 관측이 팔이 따라오는 중에 읽혀 FINISH의 hold가 팔을 약 2 mm 되돌리는 문제를 찾아, 마지막 목표에 도달(관절 0.02° 이내, 최대 3 s)한 뒤 관측하도록 고쳤다. 3차(사용자 결정: API가 막은 응답을 한 번 다시 요청)는 12회 중 10회 통과였다. 실패 2회는 다시 요청한 응답도 막힌 1회와, 도구 호출 형식 두 번 뒤 생성 code의 KeyError로 세 번 연속 실패한 1회다. 세 차례 36회에서 움직인 31회의 오차는 최대 0.97 mm이고, guard 변경과 중단은 0건, 실패 5회는 모두 모델 또는 API 쪽 문제로 로봇이 움직이지 않았다. 사용자 결정으로 4차를 Opus 5.5로 했다: **12회 모두 통과**, 오차 최대 0.58 mm, guard 변경과 중단 0건, LLM turn 26회(한 번을 빼면 회당 2회), 도구 호출 형식 0회, 약 $1.17, 회당 23-35 s. C1은 Opus 5.5로 통과했고, Sonnet 5.5는 이 chat 경로에서 실행 약 7회 중 1회를 자기 출력 문제로 실패한다. 근거는 `docs/verification/2026-12-17_capx_C1_box/`.
- C3 전 작업 영역 바닥(2026-12-17, issue #51, 사용자 결정): 운영자가 매트 위 큐브 옆까지 안전하게 내린 지점의 TCP z -0.0272 m(FK -0.0271)를 올림해 바닥을 TCP z -0.027 m로 낮췄다(이전 0.05 m에서는 손끝이 매트에서 77 mm 떠 큐브를 잡을 수 없었다). 제어기 TCP는 손끝보다 20 mm 더 나가 있어, 이 바닥에서 손끝은 매트(약 -0.012 m) 위 약 5 mm다. model note의 작업 영역 문장은 바닥을 mm 단위로, TCP와 손끝의 20 mm 차이와 매트 높이를 함께 적도록 바꿨고, 거부 문구의 경계도 소수 셋째 자리로 바꿨다(이전 `[-0.03, 0.30]`은 실제 바닥보다 낮게 읽힌다). 실물 거부 확인 통과: 여섯 면 모두 10 mm 밖은 IK server와 guard가 거부, 10 mm 안은 허용, 로봇 변화 0.0029 degree 이하. 근거는 `docs/verification/2026-12-17_capx_floor_point/`, `2026-12-17_capx_box_check/`.
- 작업 영역 y 확장(2026-12-18, issue #61, 사용자 결정): RealSense는 base -y 쪽에서 +y 방향으로 45° 내려다보므로 y는 화면의 위아래, x는 좌우다. 매트 높이의 점이 화면 안에 드는 y -0.25-+0.10 중 y를 -0.20-0.00에서 -0.25-+0.05로 넓혔다. 실물 거부 확인 통과(y -0.26, +0.06 거부, -0.24, +0.04 허용). 사용자 요청으로 TCP를 가운데(0.52, -0.10)와 y 양 끝 10 mm 안(-0.24, +0.04), TCP z 0.05에 두고 RealSense를 확인했다: SAM3 "robotic hand" 0.90-0.93, 매트 depth는 0.59-0.79 m 거리에서 z -9.6 / -13.9 / -12.5 mm(calibration -11.5 mm), patch 표준편차 0.8-1.1 mm, 유효 100 %. 큐브는 팔이 가운데와 먼 끝에 있을 때 0.92 / 0.94로 0.9 mm 안에서 같은 위치에 잡혔지만, 팔이 카메라 쪽 끝(y -0.24)에 있으면 화면 가운데를 가려 큐브의 99 %가 보이지 않았다. 그래서 인식은 팔을 home 쪽에 둔 상태에서 해야 한다. "gripper" 문장은 SAM3 점수 0.0으로 팔 전체나 레일을 잡아, Hand-E만 따로 찾는 문장은 없었다(gripper 위치는 FK로 안다). 근거는 `docs/verification/2026-12-18_capx_box_check/`, `2026-12-18_capx_y_edges/`.
- C3 실행 기록(2026-12-18, issue #61, 사용자 결정): 한 변 40 mm 주황색 큐브를 집어 5 cm 들고 2 s 이상 유지한 뒤 base ±y로 30 mm 옮겨 내려놓는다(+y, -y 번갈아). 성공은 두 단계로 기록한다: 들어서 2 s 이상 유지, 그리고 지시 방향으로 30 ± 10 mm. 시도마다 호출 30회, 900 s 제한. LLM에는 RealSense와 480 px로 줄인 `top_mid`만 보낸다(준비 실행에서 천장 카메라 3대 원본을 turn마다 보내자 9번째 호출이 HTTP 413으로 실패).

| 시리즈 | 성공(두 단계 모두) | 1회 시간 | 1회 비용(합계) | LLM 호출 | 큐브 이동 평균(범위) | 팔 이동(RTDE) |
| --- | --- | --- | --- | --- | --- | --- |
| Opus 5.5 1차(note 수정 포함) | 7/10 | 59 s(9회) | $0.28($2.76) | 4.8회 | 30.8 mm(28.6-33.7, 성공 7회) | 30.0-30.1 mm |
| Opus 5.5, 최종 note | 10/10 | 56.5 s(45-79) | $0.27($2.72) | 4.8회 | 31.4 mm(28.4-34.9) | 30.0-30.1 mm |
| Sonnet 5.5, 최종 note | 10/10 | 65.0 s(48-82) | $0.13($1.34) | 6.1회 | 30.2 mm(25.7-35.1) | 30.0-30.1 mm |
| Haiku 5.5, 최종 note(issue #63) | 1/10 | 85.5 s(41-189) | $0.014($0.14) | 8.0회(2-20) | 26.6 mm(성공 1회) | 한 번에 30 mm |

- C3 실패 분류: 1차의 실패 3회(2, 5, 6번)는 모두 내려가는 중에 손가락이 큐브에 닿아 난 protective stop이다. 열린 Hand-E(약 49 mm)와 큐브(40 mm) 사이 여유는 한쪽 약 4.7 mm인데, 45°로 보는 RealSense에서는 윗면 근처 점에 카메라 쪽 옆면이 섞여 5, 6번에서 조준점이 카메라 쪽으로 치우쳤다(6번은 7.3 mm). 큐브를 물었던 TCP를 기준으로 재면 윗면 점의 중앙값은 최대 6.3 mm, 높이 95 백분위 아래 8 mm 구간의 2-98 백분위 중점은 최대 2.7 mm 어긋났다(3회). 최종 note로 실행한 24회에서 이 중점과 큐브를 놓은 TCP의 차이는 최대 3.7 mm였다. 이 방법을 note에 적은 뒤 24회(1차 7-10번, 2차 20회) 모두 성공했고 정지는 없었다.
- C3 이동 정확도: 성공한 27회 모두 RTDE로 팔은 y로 30.0-30.1 mm, 위로 50.0-50.1 mm 움직였다. 큐브 이동의 변동계수(Opus 6.2 %, Sonnet 10.4 %)는 카메라 측정 오차와 손가락을 여닫을 때 큐브가 밀린 것이며, 모델이 명령한 거리의 차이가 아니다. 기록의 `lift_m`(35-41 mm)은 하강 중 최저점 10 mm 안에 처음 든 점을 기준으로 해 실제보다 작다.
- C3에서 확인하지 못한 것: Opus와 Sonnet은 모든 시도에서 `plan_grasp`를 쓰지 않고 SAM3와 depth로 구한 중심을 수직으로 집었다. 그래서 Contact-GraspNet 자세와 Hand-E 접근 깊이의 보정은 검증되지 않았다. 물체 한 종류, y 방향 두 위치 부근에서만 시험했다. B09(램프, 천장 카메라, 1/9)와는 물체, 센서, 방식이 달라 성공률을 직접 비교할 수 없다.
- C3 Haiku 5.5(2026-12-18, issue #63): 10회 모두 첫 동작에서 큐브를 집어 30 mm 옮겼다. 실패 9회는 모두 2 s 유지를 하지 않았고(들어서 다음 이동까지 0.4-0.9 s), 그중 7번은 방향도 반대(-y)였다. 7회(1, 3, 4, 5, 6, 8, 10번)는 큐브가 이미 옮겨진 것을 알아채지 못하고 같은 동작을 다시 해, 1, 3, 4, 6번은 큐브 위로 내려가 protective stop이 났다. 4회 모두 스크립트의 자동 복구(해제, 열기, 상승, home)가 정상 동작했다. `plan_grasp`는 4, 7, 9번에서 호출했고, 9번은 그 손가락 방향으로 그리퍼를 10° 돌렸다(위치는 depth로 구한 중심). 큐브는 거의 반듯했는데(2°) 이 때문에 약 10° 돌아간 채 놓였으므로 도움이 된 것은 아니다. 9번만 성공한 이유는 2 s 유지를 지켰기 때문이다. 시작 전 큐브를 Opus 시리즈의 시작 위치로 되돌렸다(`claude_test/place_cube.py`).
- Contact-GraspNet 사용 중지(2026-12-18, 사용자 결정): C3에서 거의 쓰이지 않아(Haiku가 손가락 방향만 한 번 사용) 코드에서 주석 처리했다. `ur7e_capx` policy는 system prompt와 실행 공간에서 `plan_grasp`를 빼고(`remove_plan_grasp`), note의 Franka 자세 설명, `CAPX_GRASPNET_URL`, GPU 쪽 설치와 시작도 끈다. 되살릴 때는 `GraspNet off` 표시가 있는 줄을 푼다. B3 시험 스크립트와 `perception/graspnet/`은 기록으로 남긴다. 그리퍼 규격도 맞지 않는다. GraspNet은 약 80 mm 열리는 Franka 그리퍼를 전제로 하는데 Hand-E는 약 50 mm 열린다. 50 mm보다 넓게 잡는 제안은 쓸 수 없고, `plan_grasp`는 폭을 돌려주지 않아 걸러낼 수도 없다. 40 mm 큐브에서 한쪽 여유는 Franka 약 20 mm, Hand-E 약 5 mm라 같은 위치 오차에도 손가락이 물체에 닿기 쉽다. 다만 이는 규격 비교이며, 제안한 자세를 Hand-E로 그대로 실행해 실패를 확인한 것은 아니다.
- C3의 정지 대응: 2, 5, 6번은 Dashboard로 해제하고 그리퍼를 연 뒤 수직으로 올려 home으로 보냈다(`claude_test/recover_from_stop.py`). 2차부터는 사용자 결정으로 스크립트가 묻지 않고 같은 순서로 복구한다(Haiku 시리즈에서 4회 동작). 근거는 `docs/verification/2026-12-18_capx_C3_*/`.
- C3은 시도마다 R3 영상을 남긴다. 성공한 시도와 대표적인 실패 시도는 영상을 그대로 보관한다.
- C3의 기준선 측정 방식은 기존 사양서 B09를 따른다.
- C4 조건(2026-12-21, issue #68, 사용자 결정): 100 mL 갈색 광구 시약병(BT1040-100, 몸통 52-56 mm, 목 36-41 mm, 뚜껑 없이 약 94 mm, 뚜껑은 쓰지 않음)과 3D 프린트 마운트 2개(`docs/objects/reagent_bottle_tile_L1_v1_tile`, 90 x 90 x 29 mm, 가장 좁은 지름 57 mm, 깊이 25 mm, 위로 67 mm까지 깔때기). Hand-E는 49 mm까지 열리므로 목을 잡아야 하고, 목 40 mm에서 한쪽 여유는 약 4.7 mm다. 지시는 목표만 적는다(마운트 형상은 알려 주지 않는다). 시도마다 호출 30회, 900 s 제한. 집기 성공은 병을 잡은 채 TCP가 40 mm 이상 올라가고 병이 원래 마운트를 벗어난 것, 꽂기 성공은 병이 다른 마운트에 앉은 것(윗면 중심이 마운트 기준점에서 25 mm 이내, 윗면 높이가 앉은 높이에서 10 mm 이내)이다. 병이 공중에 있을 때는 그리퍼를 열지 않는다. 마운트는 고정하지 않아 시도마다 몇 mm씩 밀린다(사용자 결정, "zero-shot"). 시도 전후에 팔을 옆으로 비키고 잰 값으로 마운트 기준점을 갱신하고(`mounts.json`), 마운트가 작업 영역을 벗어나거나 병이 어느 마운트에도 없거나 공중에 잡혀 있으면 시리즈를 멈춘다. 시험 script는 `claude_test/verify_capx_bottle.py`.
- C4 pilot: Sonnet 5.5 2회 x 2(0/4)와 Opus 5.5 2회(2/2)는 집계에서 뺐다. 첫 Sonnet pilot에서 home 자세의 손가락이 병 목을 가려 모델이 몸통을 겨눴고, 그 뒤 `ur7e_capx` note에 "home에서는 그리퍼가 바로 너머를 가리므로 TCP를 옆(예: (0.60, -0.02, 0.20))으로 옮기고 다음 turn에 인식하라"를 넣었다(3.5).
- C4 결과(2026-12-21/22): Opus 5.5 집기 6/10, 꽂기 4/10(평균 134 s, 시도당 $0.58, 성공 66-109 s, $0.31-0.80). Sonnet 5.5 집기 4/10, 꽂기 2/10(7번은 RTDE 연결 끊김으로 무효, 11번으로 대체. 8번은 cleanup이 Hand-E `STA ?` 읽기에서 멈춰 summary가 없어 시간과 비용은 9회 기준: 평균 122 s, $0.39, 성공 94-99 s, $0.27-0.30). 근거는 `docs/verification/2026-12-2*_capx_bottle_*/`.
- C4 실패 분류: 가장 많은 것은 B에 꽂힌 병 위로 내려가다 손가락이 입구 테두리에 닿은 protective stop이다(Opus 7, 9, 10번, Sonnet 2-5, 8번). 이때 TCP는 잰 윗면 중심에서 y로 2.7 mm 이내였고, B에서 잡은 7회 중 6회는 그보다 카메라 쪽(-y)으로 3.6-9.4 mm를 겨눴다. 열린 그리퍼로 천천히 내려 닿는 곳을 찾은 시험(`docs/verification/2026-12-22_capx_bottle_rim_probe/`)에서 손가락이 닿지 않는 구간의 중심은, 시리즈가 남긴 그대로의 병에서는 잰 중심보다 카메라 쪽으로 8 mm, 병을 똑바로 세운 뒤에는 카메라 반대쪽으로 3 mm였다. 건드리지 않은 병을 8번 재면 1 mm 안에서 같았다. 갈색 유리 입구의 깊이가 병이 선 모양에 따라 높거나 낮게 읽혀, 윗면 중심 추정의 오차가 놓임새마다 달라진다(여기서 -8에서 +3 mm). 그리퍼가 한쪽에 남기는 3-5 mm보다 크고, 고정된 치우침이 아니다. 카메라에서 먼 A에서는 구간 중심이 잰 중심보다 카메라 쪽으로 2 mm였고, 그래서 A에서는 잰 중심을 겨눠도 잡혔다. 다음은 빈 A에 꽂다가 구멍을 y로 1.7-2.6 cm 벗어난 경우다(Opus 4, 8번, Sonnet 1, 6번, 넷 중 셋은 B 쪽). 병이 B에 있을 때 비스듬한 시야에서 A 구멍의 가까운 쪽 절반이 가린다. Opus 5번은 몸통(52-56 mm)을 겨눴고, Sonnet 10번은 A 위에서 13 mm 벗어나 겨눴다.
- C4 안전: Opus 4번에서 정지 뒤 Hand-E가 40 mm 목을 물고도 object flag를 내지 않아 cleanup이 병을 든 채 팔을 올리고 home으로 보냈다(병은 마찰로 매달림). 그 뒤로 raw 위치 10-200(열림 3, 빈 닫힘 200 이상)을 잡고 있는 것으로 보고, 공중에 잡혀 있으면 팔을 움직이지 않고 운영자가 병을 받는다(Opus 5, 8번, Sonnet 1, 6번에서 동작).

### 5.5 공통 규칙

- 검증한 뒤에 commit한다. 항목마다 실제 console 출력을 PR에 붙인다.
- 통과하지 못한 항목은 그대로 기록하고 merge하지 않는다.
- 로봇이 움직이는 실행은 시작 전에 알린다. C2와 C3은 운영자가 입회한 상태에서만 수행하고, 비상 정지 버튼을 손이 닿는 곳에 둔다.
- mock 환경이나 fake driver로 검증을 대신하지 않는다. A3과 A5의 합성 data 시험은 실물 검증(A4, C2) 전의 사전 확인이다.

## 6. 운영자 준비 항목

| 번호 | 항목 | 필요한 단계 |
| --- | --- | --- |
| 1 | A0-A3, B1-B2 착수 확인 | 전체 |
| 2 | SAM3 접근 승인(상태가 바뀌면 알림) | B2 모델 load |
| 3 | RealSense를 높이 올려 45-60 degree 아래로 고정, 작업 영역 중심에서 0.5-0.71 m. 거치대는 `docs/mounts/UR7e_CaPX_카메라거치대_설계사양서.md`. 옮기기 전에 알림 | A4 측정, C2 |
| 4 | 작업 영역에 무광 mat. 알루미늄 탁자는 depth에 구멍이 생긴다 | C2, C3 |
| 5 | board를 100 %로 인쇄해 평판에 붙이고 Hand-E에 고정 | C2 |
| 6 | 폭 50 mm 미만의 시험 물체 | C3 |
| 7 | 선택: SSH key 인증, `.env`의 key 이름 정리(`GPU_HOST` 등. `USER`는 shell 변수와 겹친다) | 정리 |

## 7. 안전 장치와 위험

### 7.1 안전 장치

- 모든 동작은 기존 guard, follower의 tick당 1 degree 제한과 watchdog, controller의 보호 정지를 그대로 거친다.
- A4와 C1의 동작은 50 mm 상자 안으로 제한한다. 물체를 집는 동작은 C3와 C4에서만, 운영자 입회 하에 수행한다.
- 인식 server에는 인증이 없다. 네 포트는 실험실 network 안에만 둔다.

### 7.2 위험

| 위험 | 내용 | 대응 |
| --- | --- | --- |
| 생성 code 실행 | `capx`는 LLM의 Python을 sandbox 없이 같은 process에서 실행한다. guard는 로봇 동작을 막을 뿐이고, code는 file과 API key를 읽을 수 있다 | Claude만 사용, 이 container 안에서만 실행. 정적 검사는 2단계 |
| Python version 충돌 | CaP-X 3.10, `sam3` 3.12 이상 | server별 환경 분리, B2에서 먼저 확인 |
| gripper 형상 | Contact-GraspNet은 Franka 계열 gripper를 가정한다 | Hand-E에 맞춰 접근 깊이 보정이 필요할 수 있다. C3에서 `plan_grasp` 자세를 그대로 실행한 시도가 없어 아직 측정하지 못했다(2026-12-18) |
| depth 품질 | 반사가 심한 탁자와 물체에서 depth가 빠진다 | 무광 mat, 무광 물체로 시작 |
| 가려짐 | 팔이 카메라 시야를 가릴 수 있다 | 비스듬한 배치, 인식 전에 시야를 비우도록 note에 명시 |
| 비용과 지연 | turn마다 image 4장이 LLM에 전달된다 | C1에서 호출 수와 비용을 기록하고 필요하면 카메라 수를 줄인다 |
| 공중에 잡힌 물체 | Hand-E object flag는 마찰로 잡힌 40 mm 병 목에서 꺼질 수 있다(C4 Opus 4번) | raw 위치 10-200이면 잡고 있는 것으로 보고, 공중이면 팔을 움직이지 않는다 |
| cleanup 중 Hand-E 읽기 오류 | `STA ?` 응답(GripperError E300)을 처리하지 않아 cleanup script가 멈춘다(C4 Sonnet 8번, 안전하게 멈춤) | 아직 처리하지 않음 |

### 7.3 확인하지 못한 사항

- CaP-X의 SAM3 server가 SAM 3와 SAM 3.1 중 어느 checkpoint를 받는지.
- Contact-GraspNet 가중치에 별도 승인이 필요한지.
- GPU container에서 이미 쓰이고 있던 VRAM 4.4 GB의 용도.
- D435i 정확한 최소 거리와 거리별 오차. datasheet로 확인한다.
- C4에서 B 위 테두리 정지: 원인은 갈색 유리 입구의 깊이 오차로 좁혀졌다. B에서는 놓임새마다 -8에서 +3 mm로 달라지고 A에서는 -2 mm였다. 깊이 설정을 바꿔 이 오차를 줄일 수 있는지는 issue #71에서 따로 본다.

## 8. 참고 자료

- Inspect Robots `capx` plugin: `external/inspect-robots/plugins/inspect-robots-capx/README.md`
- CaP-X: https://github.com/capgym/cap-x , https://arxiv.org/abs/2603.22435
- SAM 3: https://github.com/facebookresearch/sam3
- Code as Policies: https://github.com/google-research/google-research/tree/master/code_as_policies
- 사전 조사 기록: issue #35, `ToDo.md` Task 16
- 연결 점검 기록: `docs/verification/2026-12-10_realsense_check/`
