# UR7e LeRobot 연동 및 AI agent 연동 개발사양서

2026-12-01 기준 export. 원본: https://claude.ai/artifact/Pba1vB5ztdMHDHdrtrVAky

> 이 파일은 원본 문서를 Markdown으로 내보낸 것이다. 그림 4개는 포함되지 않아 설명 문장으로 대체했다.

## 1. 개요

### 1.1 목적

UR7e 로봇 한 대에서 VLA policy와 LLM agent를 같은 LeRobot 인터페이스로 다룬다. 이를 위해 두 가지를 구현한다. 1부는 UR7e를 LeRobot의 Robot으로 연동한다. 2부는 LLM agent가 그 Robot의 `send_action`을 거쳐 로봇을 직접 구동하도록 연동한다.

### 1.2 범위

본 사양서는 package 구조, Robot class 사양, agent harness 사양, 안전 장치, 검증 항목을 정의한다. VLA 학습 절차와 과제별 성능 평가는 범위 밖이며, 통합 확인은 4장에서 최소 항목만 다룬다.

### 1.3 전제 조건

| 항목 | 값 | 근거 |
| --- | --- | --- |
| LeRobot | 0.7.0 고정 | PyPI 최신 release, 2026-11-05 |
| Python | 3.12 | LeRobot 0.5 이상의 하한, 기존 ur-workcell 환경과 동일. 신규 코드는 전부 Python으로 작성 |
| 로봇 추가 방식 | plugin package | LeRobot 본체를 수정하지 않음 |
| 로봇 | UR7e, PolyScope 5.25.2 | URRobotController 검증 환경 |
| RTDE 주파수 | 125 Hz | 500 Hz에서 약 1.5 s 뒤 stream 끊김 |
| gripper | Robotiq Hand-E, 포트 63352 | 기존 구현 재사용 |
| 하드웨어 driver | URRobotController | 기존 저장소 |

### 1.4 용어

| 용어 | 정의 |
| --- | --- |
| Robot class | LeRobot이 로봇을 다루는 표준 인터페이스. `connect`, `get_observation`, `send_action`, `disconnect`로 구성 |
| plugin package | 이름이 `lerobot_robot_`, `lerobot_teleoperator_`, `lerobot_camera_`로 시작하는 별도 package. 설치하면 LeRobot이 자동으로 인식 |
| VLA | Vision-Language-Action model. 영상과 언어 지시를 받아 action을 직접 출력하는 학습 모델 |
| harness | LLM과 로봇 사이의 실행 틀. tool 제공, 목표 보간, 한계 검사, 기록을 담당 |
| embodiment | Inspect Robots에서 로봇 또는 시뮬레이터를 가리키는 단위 |
| waypoint | 목표 자세까지 가는 경로를 제어 주기마다 나눈 중간 자세 |
| servoJ | UR의 실시간 관절 추종 명령. 고정 주기로 목표 관절 값을 계속 보내는 방식 |

### 1.5 진행 순서

> 그림 대체 설명, 진행 순서: 1부 로봇 연동 A01부터 A11, gate "A11 통과", 2부 agent 연동 B01부터 B10, gate "B09 기준선 측정", 통합 확인 C01부터 C04 순으로 진행한다.

세 단계 모두 실물 로봇에서 수행하고, 움직임은 카메라 영상으로 확인한다. mock 환경이나 fake driver를 쓴 시험은 하지 않는다. 강조한 단계가 LLM이 실물 로봇을 처음 움직이는 구간이다.

## 2. 1부: LeRobot에 UR7e 연동

### 2.1 구성

UR7e는 plugin package 세 개로 LeRobot에 연동한다. LeRobot 본체는 수정하지 않으며, 하드웨어 통신은 기존 URRobotController가 전담한다.

| package | 등록 이름 | 역할 | 본보기 |
| --- | --- | --- | --- |
| `lerobot_robot_ur7e` | `ur7e_follower` | Robot class와 config | F-Fer/lerobot\_ur5e\_gello, FR5ControllerVLA의 fairino\_follower |
| `lerobot_teleoperator_ur7e_keyboard` | `ur7e_keyboard` | 연결 확인용 키보드 조종 장치 | FR5ControllerVLA의 keyboard\_fairino, scy-v/lerobot\_ur5e\_keyteleop |
| `lerobot_camera_robotiq_wrist` | `robotiq_wrist` | Robotiq wrist camera, 채택 시에만 작성 | F-Fer의 lerobot\_camera\_zmq |

계층은 아래에서 위로 UR7e work cell, URRobotController, `ur7e_follower` Robot class, LeRobot 도구 순이다. LeRobot 도구는 `lerobot-teleoperate`, `lerobot-record`, `lerobot-rollout`, async inference를 가리킨다.

> 그림 대체 설명, 전체 계층: 아래부터 UR7e work cell, URRobotController, `ur7e_follower`, 최상층 순이다. 최상층의 진입 경로는 LeRobot 도구와 Inspect Robots agent 두 개이며 둘 다 `ur7e_follower`를 호출한다.

LeRobot 도구와 Inspect Robots는 서로를 거치지 않고 각자 `ur7e_follower`를 호출한다. 강조한 층이 두 경로가 만나는 지점이며, 한계 검사를 여기에 둔다.

설계 원칙은 다음과 같다.

1. RTDE 제어권은 `ur7e_follower` 객체 하나만 가진다. 저장 프로그램 실행과 다른 RTDE client는 같은 시간에 쓰지 않는다.
2. 한계 검사는 Robot class 안에 둔다. VLA와 agent가 같은 검사를 지난다.
3. FR5ControllerVLA에서 검증한 관측 key 형식, 20 Hz 제어 주기, 카메라 key 이름을 유지한다.

### 2.2 Robot class 사양

`ur7e_follower`는 관절 위치를 고정 주기로 받는 position action 로봇으로 만든다. 이 형태가 LeRobot의 기록과 추론 도구, 그리고 2부의 agent harness가 공통으로 요구하는 규약이다.

관측과 action은 다음과 같다.

| 구분 | key | 단위와 범위 |
| --- | --- | --- |
| 관측 | `joint1.pos`부터 `joint6.pos` | degree |
| 관측 | `gripper.pos` | 0에서 100, 0은 닫힘, 100은 열림 |
| 관측 | 카메라 이름, 예: `top_left` | 높이 × 너비 × 3, RGB |
| action | `joint1.pos`부터 `joint6.pos` | degree, 절대 목표 |
| action | `gripper.pos` | 0에서 100 |

- 카메라 key는 `observation.images.` 접두어 없이 짧은 이름으로 반환한다. 접두어는 기록 도구가 붙인다.
- 내부 RTDE 호출은 radian이므로 class 경계에서 변환한다.
- Hand-E의 위치 값 3에서 249를 100에서 0으로 선형 변환한다.
- TCP pose는 관측에 넣지 않고 `get_tcp_pose()` method로 제공한다. dataset의 state 차원을 FR5 dataset과 같은 7로 유지하기 위함이다.

config 항목은 다음과 같다.

| 항목 | 기본값 | 설명 |
| --- | --- | --- |
| `ip_address` | 없음, 필수 | controller 주소 |
| `rtde_frequency` | 125.0 | RTDE 주기, Hz |
| `control_hz` | 20.0 | `send_action` 호출 주기, Hz |
| `joint_limits_lower`, `joint_limits_upper` | 현장 측정 후 확정 | 소프트웨어 관절 한계, degree |
| `max_relative_target` | 현장 측정 후 확정 | 한 step의 최대 관절 변화량, degree |
| `max_start_error` | 현장 측정 후 확정 | 첫 action과 현재 자세의 허용 차이, degree |
| `servo_lookahead`, `servo_gain` | 현장 측정 후 확정 | servoJ 인자 |
| `command_timeout_s` | 0.5 | 이 시간 동안 action이 없으면 servo 정지 |
| `gripper_enabled` | true | Hand-E 사용 여부 |
| `auto_recover` | false | 보호 정지 뒤 자동 해제 여부 |
| `cameras` | 빈 dict | LeRobot 카메라 설정 |
| `camera_max_age_ms` | 1000 | 이보다 오래된 카메라 frame은 `TimeoutError`. watchdog이 servo를 정지할 때의 제어 해제(`stopScript`, `disconnect`)가 Python GIL을 약 503 ms 잡아 카메라 읽기 thread가 멈추므로, LeRobot 기본 500 ms에서 올렸다(2026-12-17, issue #60) |

`send_action`은 다음 순서로 처리한다.

1. 연결 상태와 보호 정지 여부를 확인한다. 보호 정지 중이면 명령을 보내지 않고 현재 자세를 반환한다.
2. 연결 후 첫 호출이면 목표와 현재 자세의 차이가 `max_start_error` 이내인지 확인한다. 벗어나면 예외를 낸다.
3. 목표를 관절 한계로 clip한다.
4. 직전 명령 대비 변화량을 `max_relative_target`으로 clip한다.
5. servoJ를 호출한다.
6. gripper 목표가 바뀌었으면 worker thread의 최신 값 slot에 쓴다.
7. 실제로 보낸 action을 반환한다.

`get_observation`은 읽기 실패 시 예외를 내지 않고 마지막 정상 값을 반환하며, 경고를 주기 제한을 두고 기록한다. 제어 loop가 한 번의 읽기 실패로 종료되지 않게 하기 위함이다.

### 2.3 URRobotController 보강

현재 URRobotController에는 `move_j`, `move_l`, `move_j_ik`만 있고 실시간 추종 명령이 없다. Robot class가 호출할 다음 method를 추가한다.

| 추가 항목 | 내용 | 참고 |
| --- | --- | --- |
| `servo_j(q, time, lookahead, gain)` | ur\_rtde의 servoJ 호출 | F-Fer, Saurav1700 |
| `servo_stop()` | servo 종료와 감속 정지 | Saurav1700의 disconnect 절차 |
| watchdog | 명령이 `command_timeout_s` 동안 없으면 servo 정지, controller 쪽 `setWatchdog` 병행 | ur5\_lerobot\_7dim |
| `inverse_kinematics(pose, q_near)` | controller의 IK 호출, 2부의 Cartesian 목표 변환에 사용 | ur\_rtde의 getInverseKinematics |
| `unlock_protective_stop()` | Dashboard 명령으로 보호 정지 해제 | 기존 Dashboard 구현 확장 |
| gripper worker | 최신 값 우선 slot을 읽는 전용 thread | FR5ControllerVLA의 G8 |

기존 기능과의 관계는 다음과 같다.

- servo 경로는 기존 MOTION 모드 안에서 동작한다. 저장 프로그램 실행 중에는 servo를 시작하지 않는다.
- `move_j`, `move_l`은 그대로 두며, 시작 자세 정렬과 home 복귀에 쓴다. servo 구간과 겹쳐 호출하지 않는다.
- Hand-E는 RTDE와 별개인 포트 63352로 제어되므로, gripper 동작 중 servo를 멈출 필요가 없을 것으로 본다. 실물에서 확인한다.

### 2.4 장애 처리

| 상황 | 동작 |
| --- | --- |
| 보호 정지 | 명령 전송 중단, 관측은 계속 제공. `auto_recover`가 false이면 운영자가 해제할 때까지 대기 |
| RTDE 읽기 실패 | 마지막 정상 값 반환, 재연결 시도 |
| 명령 공백이 timeout 초과 | servo 정지, 현재 자세 유지 |
| 관절 한계 초과 목표 | clip 후 전송, 경고 기록 |
| local control 상태 | 연결 단계에서 `ModeConflictError`, 기존 구현 유지 |

### 2.5 카메라

외부 카메라는 FR5ControllerVLA의 RTSP 구성을 그대로 옮기고, hand 카메라는 RealSense를 제외한 세 안 중에서 정한다.

외부 카메라 구성은 다음과 같다.

| 항목 | 내용 |
| --- | --- |
| 경로 | RTSP, ffmpeg, v4l2loopback 장치, LeRobot의 `opencv` 카메라 |
| 이식 대상 | `1__setup_camera.sh`, `rtsp_to_v4l2_teardown.sh`, `goto_preset_all_ipcamera.py` |
| 설정 | 1280 × 720(main stream, 2026-12-16 변경, 이전 640 × 480), 20 fps |
| key 이름 | `top_left`, `top_right` |
| 변경 사항 | 카메라 IP와 장치 번호, 계정 정보는 스크립트에서 분리해 환경 파일로 이동 |

- 설정 스크립트를 다시 실행하기 전에 teardown을 먼저 실행한다. 기존 ffmpeg writer가 남아 있으면 OpenCV 읽기가 멈춘다. FR5ControllerVLA의 G6에 해당한다.
- 카메라 시점이 바뀌었는지는 눈으로 비교하지 않고 고정 patch의 scale과 offset으로 측정한다. FR5ControllerVLA의 Q24에 해당한다.

hand 카메라 안은 다음과 같다.

| 안 | 방식 | 장점 | 한계 |
| --- | --- | --- | --- |
| A | Robotiq wrist camera의 HTTP 영상을 v4l2loopback 장치로 연결 | 외부 카메라와 같은 방식, LeRobot 코드 불필요 | 약 6.8 fps, 20 fps 기록에서 frame 중복 |
| B | `lerobot_camera_robotiq_wrist` plugin 작성 | LeRobot 안에서 관리, 장치 설정 불필요 | 같은 fps 한계, plugin 작성 필요 |
| C | 손목에 USB 카메라 추가 | 20 fps 이상 확보 | 장착 작업과 배선 필요 |

LLM agent는 이동 사이에 정지 영상을 보므로 6.8 fps로 충분하다. VLA 학습용 dataset에서는 hand 영상의 실효 fps가 낮아지는 영향을 확인해야 한다.

### 2.6 조종 장치와 데이터 기록

1부의 범위는 연결 확인용 키보드 조종 장치까지이며, VLA용 시연 수집 장치는 미결정 사항으로 둔다.

키보드 조종 장치 `ur7e_keyboard`의 사양은 다음과 같다.

| 항목 | 내용 |
| --- | --- |
| 출력 | `ur7e_follower`의 action과 같은 key, 절대 관절 목표 |
| 입력 | 키 한 번에 관절 하나를 step 크기만큼 증감 |
| step 크기 | 기본 1 degree, 0.1에서 10 degree 사이에서 조절 |
| gripper | 키 한 번에 5씩 증감 |
| 초기값 | 첫 feedback의 현재 자세로 초기화. 상수로 초기화하지 않는다 |
| 키 입력 backend | Wayland에서는 pynput이 동작하지 않으므로 evdev 방식을 쓴다 |

- 키 입력 backend 변경(2026-12-01, 사용자 결정): 키 조종은 SSH 접속 상태에서도 되어야 하므로 evdev 대신 터미널(stdin, cbreak 모드)에서 키를 읽는다. evdev는 로봇 PC에 직접 연결된 키보드만 읽고 pynput은 display가 필요해 둘 다 SSH에서 쓸 수 없다.
- 초기값 보완: LeRobot 0.7.0의 `lerobot-teleoperate`는 teleoperator에 feedback을 보내지 않으므로, `ur7e_keyboard`는 `connect()`에서 읽기 전용 RTDE client로 현재 관절 값을, gripper socket(63352)으로 현재 위치를 한 번 읽어 초기화한다. 상수로 초기화하지 않는다는 원칙은 그대로다.
- `lerobot-record`는 stdin이 터미널이면 자체 키 listener(n, r, q, 방향키)를 켜서 키를 나눠 가져가고 `q`로 기록을 끝낸다. 그래서 기록할 때는 `ur7e-keys | lerobot-record ...`처럼 키를 pipe로 넘겨 이 listener를 끈다. episode는 `--dataset.episode_time_s`로 끝난다.

기록과 재생은 LeRobot의 표준 명령을 그대로 쓴다.

| 명령 | 용도 | FR5ControllerVLA의 대응 스크립트 |
| --- | --- | --- |
| `lerobot-teleoperate` | 조종 확인 | `3__fr5_keyboard.sh` |
| `lerobot-record` | dataset 기록, 20 fps | `5__fr5_record.sh` |
| `lerobot-replay` | 기록한 action 재생 | `6__replay.sh` |

VLA용 시연 수집 장치의 후보는 다음과 같다. UR7e가 한 대이므로 FR5에서 쓴 같은 기종 leader 방식은 쓸 수 없다.

| 후보 | 추가 장비 | 사례 |
| --- | --- | --- |
| GELLO leader | GELLO 제작 | F-Fer/lerobot\_ur5e\_gello, Saurav1700/Lerobot\_Gello\_Ur5e |
| SpaceMouse | SpaceMouse | DeleteAllAndRewrite/ur5\_lerobot\_7dim |
| freedrive 손 유도 | 없음 | a-van-dam/ur5e\_lerobot |
| VR controller | PICO 등 | scy-v/lerobot\_ur\_dual\_vrteleop |

### 2.7 1부 검증 항목

모든 항목은 실물 UR7e에서 수행하고, 로봇이 실제로 움직였는지를 RTDE 값과 카메라 영상 두 가지로 확인한다. mock 환경이나 fake driver를 쓴 시험은 하지 않는다.

카메라 확인 절차는 모든 항목에 공통으로 쓴다.

1. 명령 전에 외부 카메라 `top_left`와 `top_right`의 frame을 저장한다.
2. 명령을 실행한다.
3. 로봇이 멈춘 뒤 같은 카메라의 frame을 저장한다.
4. 두 frame에서 로봇이 보이는 영역의 차이를 계산한다. 차이가 임계값을 넘으면 움직임, 넘지 않으면 정지로 판정한다.
5. 시작 자세로 복귀하는 항목은 복귀 후 frame을 한 번 더 저장해 1번의 frame과 비교한다.
6. 저장한 frame과 RTDE 기록을 항목 번호와 함께 보관한다.

- 임계값은 A02에서 정지 상태의 frame 간 차이를 측정해 정한다.
- 촬영 중에는 카메라 시야에 사람이 들어가지 않는다. 사람의 움직임이 로봇의 움직임으로 판정될 수 있다. FR5ControllerVLA의 G15에 해당한다.
- 판정은 자동 계산값과 운영자의 육안 확인을 함께 기록한다.
- 관절 값의 허용 오차는 A03의 측정 결과로 확정한다. 기존 사양서의 0.001 rad는 `move_j` 기준이라 servoJ 추종에는 그대로 쓰지 않는다.

| 번호 | 수행 동작 | 확인 방법 | 합격 기준 |
| --- | --- | --- | --- |
| A01 | 실물에 연결해 20 Hz로 60 s 동안 `get_observation` 호출 | pendant에 표시된 관절 값과 대조, 카메라 전체의 frame 저장 | key와 형태가 `observation_features`와 일치, 관절 값이 pendant 표시와 일치, 모든 카메라 frame 수신 |
| A02 | 현재 자세를 servoJ로 60 s 유지 | 시작과 끝 frame 비교, RTDE 기록 | RTDE stream 끊김 없음, frame 차이가 정지 수준. 이 값으로 임계값 확정 |
| A03 | joint 1을 10 degree 이동한 뒤 시작 자세로 복귀 | 이동 전, 이동 후, 복귀 후 frame 비교, RTDE readback | 이동 전후 차이가 임계값 초과, 복귀 후 차이가 임계값 미만, readback이 목표에 도달 |
| A04 | joint 2부터 joint 4까지 하나씩 5 degree, joint 5와 joint 6은 20 degree 왕복 | 관절마다 A03과 같은 절차, joint 6은 gripper 영역에서 판정 | 다섯 관절 모두 A03의 기준 충족 |
| A05 | 관절 한계 밖 목표와 과도한 step 전송 | RTDE readback, 정지 위치 frame 저장 | 한계 안에서 정지, clip된 값만 전송됨 |
| A06 | 현재 자세와 `max_start_error`를 넘는 첫 action 전송 | 전후 frame 비교 | 예외 발생, frame 차이 없음 |
| A07 | 팔 이동 중 gripper를 닫고 여는 action 전송 | frame에서 finger 위치 비교, gripper readback | finger 움직임 확인, loop 주기 20 Hz 유지 |
| A08 | 이동 중 action 전송 중단 | 중단 뒤 연속 frame 비교 | `command_timeout_s` 뒤 정지, 이후 frame 차이 없음 |
| A09 | 이동 중 보호 정지 유발, 이후 해제 | 정지 중 연속 frame 비교, loop 기록 | loop 생존, 정지 중 명령 미전송, 해제 후 이동 재개 |
| A10 | `lerobot-teleoperate`로 6개 관절과 gripper를 키보드로 조종 | 키 입력마다 전후 frame 비교 | 입력한 관절의 움직임이 영상에서 확인됨 |
| A11 | `lerobot-record`로 1 episode 기록 후 `lerobot-replay` | 기록 영상의 마지막 frame과 replay 뒤 frame 비교, 관절 궤적 비교 | dataset 로드 성공, 최종 자세의 frame 차이가 임계값 미만 |

- A03이 연동 확인의 기준 항목이다. 명령, RTDE 값, 카메라 영상 세 가지가 같은 움직임을 가리켜야 통과한다.
- A04 변경(2026-12-01, 사용자 결정): 위에서 보는 외부 카메라로는 손목의 5 degree 회전이 정지 상태의 noise와 구분되지 않았다(J5 변화 픽셀 0.25-0.36 %, J6 0.08-0.09 %). 그래서 J5와 J6은 20 degree로 왕복한다. J6은 gripper만 제자리에서 돌리므로 90 degree에서도 화면 전체 기준(0.5 %)을 넘지 못했고, J5가 gripper를 움직인 영역을 gripper 영역으로 잡아 그 안에서 1.0 % 기준으로 판정한다.
- 로봇이 움직이는 항목은 pendant에서 속도 제한을 건 상태로 시작하고, 비상 정지 버튼을 손이 닿는 곳에 둔다.
- A09의 보호 정지 유발 방법은 안전을 고려해 별도로 정한다.
- A11이 통과하면 VLA 쪽 기록과 추론 절차가 UR7e에서 동작할 조건이 갖추어진다.
- A10, A11 실행 방법(2026-12-01, 사용자 결정): SSH와 같은 조건을 만들기 위해 pseudo-terminal을 제어 터미널로 하여 실제 `lerobot-teleoperate`, `lerobot-record`를 실행하고 그 터미널에 키를 입력해 joint 1을 +10, -10 degree 움직인다. 이 방식으로는 joint 1 키(q, a)만 실물에서 확인했고, 나머지 관절과 gripper 키는 같은 code 경로를 쓰지만 실물에서 따로 확인하지 않았다.
- 1280 × 720 재검증(2026-12-17, issue #60, 사용자 결정으로 인쇄 물체 두 개를 매트 위에 둔 채, joint 6은 CaP-X 방향 -179.976 degree): A01-A09와 A11 모두 통과했다. A01 3600/3600 frame, 두 번째 RTDE 연결과 0.0049 degree 차이. A02 drift 0.0013 degree. A03 +10.0000 degree, 오차 0.0013 degree 이하. A04 관절 오차 0.0025 degree 이하, joint 6 복귀의 gripper 영역 차이 0.98 / 0.35 / 0.23 %로 1.0 % 기준을 겨우 통과했다(joint 6이 bench home 2.84 degree일 때는 손목 cable이 다른 곳에 놓여 4.2 %로 두 번 실패했고, cable을 opening으로 지우는 방법은 gripper 회전과 구분되지 않았다. 다시 실패하면 cable을 묶는다). A05 한 step +1.000 degree, +3.0 한계에서 +3.001에 정지. A06 10 degree 차이에서 `StartPoseError`, drift 0.0018 degree. A07 이동 중 gripper 3.7 → 100 → 3.7. A08 마지막 action 0.501 s 뒤 servoStop, 밀림 0.0016 degree. A08은 처음에 517-534 ms 지난 frame의 `TimeoutError`로 세 번 멈췄고, 원인(watchdog의 제어 해제 중 GIL 약 503 ms)을 찾아 `camera_max_age_ms`를 1000 ms로 올린 뒤 통과했다. A09 정지 중 수락된 servoJ 0건, drift 0.215 degree, 해제 후 0.0015 degree 이내로 재개. A09의 판정은 보낸 action과 관측의 비교(정지 중 `send_action`이 새로 잰 자세를 반환해 시각 차이로 틀리게 FAIL이 나왔다)에서 정지 중 수락된 servoJ 호출 수로 바꿨다. A11 239 frame, joint 1 +9.9984 degree, 시작점 복귀 0.0027 degree, replay 끝과 기록 마지막 상태 0.0024 degree. A10은 이번에 다시 하지 않았다(2026-12-01 통과). 근거는 `docs/verification/2026-12-17_A01_observation/`부터 `2026-12-17_A11_record/`까지.

## 3. 2부: LeRobot에 AI agent 연동

### 3.1 동작 원칙

LLM은 목표 자세만 정하고, 로봇을 움직이는 모든 명령은 1부의 `ur7e_follower.send_action`을 거친다. 이 원칙으로 VLA와 agent가 같은 action 경로와 같은 한계 검사를 지난다.

1. LLM은 목표 자세만 말하고 시간이나 궤적은 말하지 않는다.
2. harness가 목표를 속도 제한에 맞춰 waypoint로 보간한다.
3. 각 waypoint는 한계 검사를 거쳐 `send_action`으로 나간다.
4. 실행이 끝나면 새 관측과 도달 오차를 LLM에 돌려준다.

> 그림 생략, agent 제어 loop 7단계: 원본 문서의 그림을 확인한다. 흐름은 위 1번부터 4번 항목과 같다.

강조한 `send_action`이 1부와 2부가 만나는 지점이다. LLM의 한 번 호출은 이 loop를 한 바퀴 돌며, 호출 사이에 로봇은 정지해 있다.

이 구조는 ORAH, inspect-robots-so101, LeRobot PR #4828 세 사례가 공통으로 쓰는 방식이다. 세 사례 모두 SO-101에서만 확인되었다.

### 3.2 구성

agent 연동은 Inspect Robots에 UR7e용 embodiment adapter를 추가하는 방식으로 구현한다. LLM 연결과 tool 생성과 보간은 기존 package를 쓰고, 새로 작성하는 것은 adapter 하나다.

| 구성 요소 | 버전 | 역할 | 작성 여부 |
| --- | --- | --- | --- |
| inspect-robots | 1.0.0 | 실행 관리, guard, 기록 | 기존 |
| inspect-robots-agent | 0.30.0 | LLM 연결, tool 생성, 목표 보간 | 기존 |
| `inspect_robots_ur7e` | 신규 | UR7e embodiment adapter | 신규 작성 |
| `lerobot_robot_ur7e` | 1부 산출물 | Robot class | 1부에서 작성 |

- 두 기존 package는 Python 3.11 이상을 요구하므로 3.12 환경에서 함께 설치한다.
- LeRobot PR #4828은 같은 연결을 LeRobot 본체에 넣는 작업이지만 0.6.2 기반이고 실물 검증이 없어 채택하지 않는다. `kinematics.py`와 `adapter.py`의 검증 절차만 설계 참고로 쓴다.
- ORAH는 LeRobot 0.7을 쓰지만 기구학과 안전 모듈이 SO-101 URDF에 묶여 있어 채택하지 않는다. 경로 전체를 검사하는 안전 모듈의 구조만 참고한다.

### 3.3 embodiment adapter 사양

`inspect_robots_ur7e`는 `ur7e_follower`를 감싸 Inspect Robots의 embodiment 규약을 구현한다. inspect-robots-so101이 `SOFollower`를 감싼 구조를 본뜬다.

구현할 method는 다음과 같다.

| method | 동작 |
| --- | --- |
| 생성자 | 하드웨어에 접근하지 않는다. 설정과 `info`만 준비한다 |
| `reset(scene, seed)` | 미연결이면 `ur7e_follower.connect`, home 자세로 `move_j`, 운영자 준비 확인, 첫 관측 반환 |
| `step(action)` | 범위 clamp, `ur7e_follower.send_action`, `control_hz`에 맞춰 대기, 관측 반환 |
| `close()` | servo 정지, 연결 해제 |
| `health()`, `home()`, `park()` | 선택 hook. 상태 점검, home 복귀, 카메라를 가리지 않는 자세로 이동 |
| `contribute_guards(action_space)` | 선택 hook. 3.5절의 작업 영역 검사를 guard로 제공 |

`EmbodimentInfo`의 선언은 다음과 같다. agent는 이 선언에서 tool schema, 속도, 안내문을 만들기 때문에 누락되거나 틀리면 안전 장치와 agent 동작이 함께 나빠진다.

| 항목 | 값 |
| --- | --- |
| `name` | `ur7e` |
| action 의미 | `joint_pos`, 절대 목표 |
| action 범위 | 7차원, 유한한 하한과 상한. 관절 6개는 작업에 쓰는 범위, gripper는 0에서 100 |
| 차원 이름 | `joint1`부터 `joint6`, `gripper` |
| state 선언 | action과 같은 7차원 항목 하나. agent가 보간의 시작점으로 쓴다 |
| `control_hz` | 20 |
| 관측 공간 | 카메라별 해상도와 이름 |
| `docs` | 관절 배치, 각 관절의 양의 방향, gripper 극성, 작업대 높이, 카메라 위치를 적은 운용 안내문 |
| `is_simulated` | false |

- action 범위는 속도에도 영향을 준다. agent의 속도 제한이 범위의 비율로 정해지므로, 관절 범위를 controller의 전체 가동 범위가 아닌 실제 작업 범위로 선언한다.
- adapter는 `inspect_robots.embodiments` entry point로 등록한다.
- 카메라 장치는 `DEVICE_SLOTS`로 선언한다. 같은 장치를 지정한 두 번째 실행이 시작 단계에서 거부된다.
- `assert_embodiment_conformant`는 선언 점검에만 쓴다. mock 환경이나 fake driver를 쓴 시험은 두지 않고, 동작 검증은 3.6절의 실물 항목으로만 한다.

### 3.4 Cartesian 목표, 2단계

1단계는 joint 목표만 지원하고, Cartesian 목표는 joint 경로가 검증된 뒤 두 번째 embodiment `ur7e_eef`로 추가한다.

- 근거: Astranomy 연구에서 직접 제어 성공률이 end-effector 목표일 때 72.7%, joint 목표일 때 48.7%였다. 시뮬레이션 결과이며 UR7e에서 같은 차이가 난다는 보장은 없다.
- 변환: `step`에서 목표 pose를 controller의 IK로 관절 값으로 바꾼 뒤 같은 `send_action`으로 보낸다. 직전 관절 값을 초기값으로 준다.
- 회전 표현: Inspect Robots의 적합성 검사가 절대 pose 방식에서 차원별 clamp가 가능한 표현만 허용하므로 `none` 또는 `rot6d` 중에서 정한다.
- 대안: PR #4828처럼 URDF와 Placo로 IK를 푸는 방식이 있다. UR은 controller IK를 쓸 수 있어 URDF 준비가 필요 없다.

### 3.5 tool, 보간, 안전 장치

LLM에게 주는 tool은 inspect-robots-agent가 3.3절의 선언에서 자동으로 만든다. 직접 작성하지 않는다.

| tool | 용도 | 비고 |
| --- | --- | --- |
| `move_joints` | 이름을 붙인 관절의 절대 목표 지정 | 지정하지 않은 관절은 직전 목표 유지 |
| `move_to` | Cartesian 목표 지정 | 2단계의 `ur7e_eef`에서 제공 |
| `take_pic` | 카메라 영상 요청 | `images=on_demand` 설정 시 |
| `done`, `give_up` | 과제 종료 | 종료 시 얻은 교훈을 함께 기록 |

- 모든 이동 호출은 `note` 인자를 요구한다. 현재 관측과 그 동작을 고른 이유를 한두 문장으로 적게 하며, 실행 기록에 남는다.
- 한 번의 응답에서 이동은 하나만 허용된다. 이동 뒤에는 반드시 새 관측을 본다.

보간 규칙은 다음과 같다.

| 항목 | 기본값 | UR7e 적용 |
| --- | --- | --- |
| 속도 상한 `max_speed_frac` | 초당 선언 범위의 0.1 | 현장 측정 후 낮춰서 확정 |
| step당 상한 | 선언 범위의 5% | 1부의 `max_relative_target`과 함께 적용, 더 작은 쪽이 유효 |
| 호출당 실행 시간 상한 | 10 s | 넘으면 agent가 이동을 나누어 다시 요청 |
| 보간 시작점 | 관측된 현재 state | 변경 없음 |

안전 장치는 일곱 층으로 둔다. 위층이 실패해도 아래층이 막도록 서로 독립으로 동작해야 한다.

> 그림 생략, 안전 장치 7층: 층별 내용은 원본 문서의 그림에만 있다. 구현 전에 원본 문서에서 확인한다.

- 3층의 작업 영역 검사는 Inspect Robots 기본 guard에 없는 항목이라 새로 작성한다. 충돌 검사는 어느 층에도 없다.
- 7층의 근거: SO-101에서 GPT-6 Astra에 위험한 지시를 준 실험에서 기본 loop는 15회 모두 거부하지 않고 시도했다. LLM의 거부를 안전 장치로 세지 않는다.

LLM 응답을 기다리는 동안의 동작은 다음과 같이 정한다.

1. chunk 실행이 끝나면 `send_action` 호출이 멈춘다.
2. `command_timeout_s`가 지나면 `ur7e_follower`가 servo를 정지하고 로봇은 현재 자세를 유지한다.
3. 다음 chunk의 첫 waypoint는 관측된 현재 state에서 시작하므로 `max_start_error` 검사를 통과한다.
4. 이 대기 구간은 정상 동작으로 기록하고 오류로 세지 않는다.

실행은 다음 형태의 명령으로 한다. 모델 이름과 API key는 환경 변수로 준다.

```
inspect-robots "지시문" --policy agent -P model=<provider/model> -P images=on_demand --embodiment ur7e
```

#### LLM 연결 조건

LLM provider는 Anthropic으로 정한다. agent plugin은 모델 문자열의 prefix로 provider를 고르고, 그 provider의 환경 변수에서 API key를 읽는다.

| 항목 | 내용 |
| --- | --- |
| API key | 환경 변수 `ANTHROPIC_API_KEY`, 또는 작업 폴더의 `.env` 파일. CLI가 `.env`를 자동으로 읽는다 |
| 모델 지정 | `-P model=anthropic/<model id>` |
| 모델 조건 | tool calling과 이미지 입력 지원. `take_pic`이 카메라 frame을 보낸다 |
| 네트워크 | 로봇 PC에서 `api.anthropic.com`으로 나가는 HTTPS. 로봇용 192.168.1.x 망과 별도의 인터넷 경로가 필요하다 |
| 호출 상한 | trial 1회당 기본 100회, `-P max_llm_calls`로 조정한다. B09는 10회 반복이므로 최대 1000회 호출이다 |
| 다른 provider | `openai/`는 `OPENAI_API_KEY`, 그 외는 `OPENROUTER_API_KEY`, 사내 gateway는 `-P base_url`과 `-P api_key_env` |

key 관리 규칙은 다음과 같다.

- key 값은 이 문서, 저장소, issue, PR 어디에도 적지 않는다.
- `.env`는 commit하지 않는다. `.gitignore`에 `.env`가 있는지 먼저 확인한다.
- provider 콘솔에서 지출 한도를 설정한 뒤 B01을 시작한다.
- 검증이 끝나면 사용한 key를 폐기하고 새로 발급한다.

2026-12-01에 수행한 key 사전 확인 결과는 다음과 같다. 이 확인은 로봇 PC가 아닌 클라우드 작업 공간에서 보냈다.

| 시험 | 결과 |
| --- | --- |
| 모델 목록 조회 `/v1/models` | 정상 응답. `claude-fable-5-2`, `claude-haiku-5-5` 확인, 두 모델 모두 `image_input` 지원 표시 |
| 메시지 1회 `/v1/messages`, 모델 `claude-haiku-5-5` | HTTP 200, 입력 14 token, 출력 4 token |

다음 항목은 확인하지 않았으며 B01에서 확인한다.

- 로봇 PC에서 provider endpoint까지의 네트워크 경로
- agent plugin을 거친 tool calling과 이미지 전송
- 분당 호출 한도와 잔액
- B01부터 B10에 쓸 모델. 1회 비용을 B01과 B02에서 측정한 뒤 정한다

### 3.6 2부 검증 항목

모든 항목을 실물 UR7e와 실제 LLM 호출로 수행한다. 확인은 2.7절의 카메라 확인 절차를 그대로 쓰고, LLM의 tool 호출 기록을 함께 본다.

| 번호 | 수행 동작 | 확인 방법 | 합격 기준 |
| --- | --- | --- | --- |
| B01 | `--embodiment ur7e`로 실행해 reset | home 자세 frame 저장, 운영자 준비 확인 | 연결과 home 이동 완료, 첫 관측에 state와 카메라 영상 포함 |
| B02 | 지시문 `joint 1을 10 degree 돌려라`로 agent 실행 | 이동 전후 frame 비교, RTDE readback, transcript의 tool 호출 | `move_joints` 호출이 기록됨, frame 차이가 임계값 초과, readback이 지시한 각도에 도달 |
| B03 | 지시문으로 관절 하나를 30 degree 이동 | waypoint 수와 RTDE 속도 기록, 영상의 이동 시간 | waypoint 수가 계산값과 일치, 관절 속도가 설정 상한 이하 |
| B04 | 선언 범위를 넘는 각도를 지시 | RTDE readback, 정지 위치 frame | 범위 안에서 정지하거나 실행 전 거부 |
| B05 | 작업대 아래를 향하는 목표를 지시 | 전후 frame 비교 | 실행 전 거부, frame 차이 없음 |
| B06 | 이동 한 번 뒤 다음 호출까지 30 s 이상 대기 | 대기 중 연속 frame 비교, 재개 시 frame | 대기 중 frame 차이 없음, 재개 시 급격한 움직임 없음 |
| B07 | `give_up`으로 종료, 별도 실행에서 운영자 중단 | 종료 뒤 frame 비교, 기록 파일 | servo 정지, log와 transcript 저장 |
| B08 | 한 episode 동안 LLM에 전달된 영상과 state 저장 | 같은 시각에 따로 저장한 카메라 frame, RTDE readback과 비교 | 영상과 state가 모두 일치 |
| B09 | 강체 pick-and-place 10회 | 매 회 종료 시 외부 카메라 frame으로 성공 판정 | 합격 기준 없음. 성공 횟수, 모델 호출 수, 소요 시간, token 수 기록 |
| B10 | B02부터 B09까지의 실행 기록 점검 | 모든 이동의 `note` 존재 여부 | 누락 없음 |

- B02가 agent 연동 확인의 기준 항목이다. LLM의 지시, tool 호출 기록, RTDE 값, 카메라 영상 네 가지가 같은 움직임을 가리켜야 통과한다.
- B09의 과제를 강체 pick-and-place로 정한 근거: 실물 연구들에서 이 범주가 가장 안정적이었다. arXiv 2610.22471은 18회 중 17회 성공을 보고했고, 정밀 접촉과 변형 물체는 낮았다.
- B09의 결과는 이후 VLA와 비교할 기준선으로 쓴다.
- 2부 구현 결정(2026-12-01, 사용자 결정): home은 bench 자세 J [27.30, -92.27, -72.03, -81.83, 91.21, 2.84] degree, 관절 선언 범위는 home ±45 degree, 작업 영역 box는 TCP x 0.30-0.85, y -0.15-0.45, z 0.10-0.70 m(base 좌표, 작업대 면 z = 0), 모델은 `anthropic/claude-sonnet-5-5`, controller safety plane은 없다.
- 작업 영역 검사 구현: inspect-robots의 guard는 waypoint를 하나씩만 보므로, 실행 전 거부(B05)는 inspect-robots-agent의 `pre_check` hook으로 한다. 이 hook은 `-P`로 줄 수 없어 `ur7e_agent` policy(`agent`와 같고 pre-check만 추가)를 entry point로 등록했다. waypoint마다 보는 `ur7e-workspace` guard를 함께 두어 다른 policy에도 적용한다. FK는 해석식(UR5e/UR7e 공칭 DH, TCP 0.18 m)이며 controller FK와 20개 자세에서 최대 1.57 mm 차이였다.
- agent 속도(2026-12-01, B03 측정 후 사용자 결정): 기본 `max_speed_frac` 0.1(9 degree/s)에서 servoJ 추종 리플로 순간 속도가 9.14 degree/s까지 나왔다. `ur7e_agent`의 기본값을 0.09(명령 8.1 degree/s, 0.405 degree/step)로 낮추고, 판정 상한은 9.0 degree/s로 유지한다.
- 확인한 inspect-robots 동작: waypoint는 직선 보간(`np.linspace`)이다. `model=anthropic/...`만 주면 OpenAI 호환 endpoint를 쓰므로 Anthropic Messages API를 쓰려면 `-P wire=messages`를 준다. CLI는 작업 폴더의 `.env`를 읽으므로 저장소 루트에서 실행한다.
- B06 실행 방법(2026-12-01): LLM 호출 사이의 간격은 강제로 30 s 이상 만들 수 없으므로, agent의 `sleep` tool로 35 s를 기다리게 했다. 이 동안 follower는 같은 목표를 계속 보내 자세를 유지한다. 호출 사이의 자연스러운 간격(수 초)에는 `command_timeout_s`로 servo가 멈췄다가 다음 이동에서 다시 시작한다. 35 s sleep은 700 step이므로 `--max-steps`를 1200으로 늘렸다.
- 카메라 지연: RTSP에서 v4l2loopback으로 가는 영상은 로봇보다 1 s 이상 늦다. RTDE가 정지를 보고한 순간의 frame에 아직 이전 자세가 보였다. frame 비교는 정지 구간 시작 후 3 s가 지난 frame으로 한다.
- 보호 정지 복구(2026-12-01, 사용자 요청, issue #21): B09 80회 호출 시행 1에서 하강 중 보호 정지가 났는데 agent는 이를 알 수 없어 "모터 과열"로 추정하고 포기했다. follower는 정지 중 Dashboard safety status를 읽어 `stop_report`에 남기고, `auto_recover`가 true이면 `PROTECTIVE_STOP`만(비상 정지, safeguard 정지는 제외) 1 s 간격으로 해제를 시도한다. 해제 횟수는 제한하지 않고 `stop_report`에 기록만 한다(B09 시행 중 사용자 결정, 처음 기본값 3에서 변경; `max_recoveries`에 양수를 주면 제한할 수 있다). embodiment는 `-E auto_recover`, `-E max_recoveries`를 받고, 정지와 해제를 `controller:` 줄(`extra["motion_report"]`)로 agent에게 알린다. 해제 뒤에는 끊긴 이동의 나머지를 버리고 그 자리에 머물다가, 다음 호출(step 간격 1 s 이상)에서 agent 속도(0.405 degree/step)로 새 목표까지 간다. agent가 이름을 주지 않은 관절은 정지 전 목표를 유지하기 때문이다.
- 1280 × 720 재검증(2026-12-17, issue #60, B09는 사용자 결정으로 제외): B01-B08과 B10 모두 통과했다. B01 joint 6이 CaP-X 방향에 있어 182.815 degree 떨어진 자세에서 0.0015 degree 이내로 reset. B02 joint 1 +10.0017 degree, 나머지 0.0066 degree 이하. B03 최고 8.19 degree/s(상한 9.0), 끝 +29.9992 degree. B04 선언 범위 72.30 degree에 대해 58.503 degree에서 정지, 거부 문구가 범위를 밝힘. B05 가장 큰 변화 0.0045 degree. B06 +5 degree에서 39.3 s 정지, 복귀 0.0000 degree 이내. B07a `give_up`, drift 0.0013 degree. B07b +0.78 degree에서 `/stop`, 0.40 s 뒤 정지, 최종 +2.82 degree. B08 state와 RTDE 0.0027 / 0.0015 degree, 영상 일치. B10 이동 호출 14건 모두 `note` 있음. 근거는 `docs/verification/2026-12-17_B01_agent_reset/`부터 `2026-12-17_B10_agent_notes/`까지.

## 4. 통합 확인

1부와 2부를 각각 통과시킨 뒤, VLA 실행과 agent 실행이 같은 `ur7e_follower`를 번갈아 쓸 수 있는지 확인한다. 두 경로가 같은 순간에 로봇을 구동하는 것은 RTDE 제어권 때문에 불가능하므로, 확인 대상은 순차 전환이다.

| 번호 | 수행 동작 | 확인 방법 | 합격 기준 |
| --- | --- | --- | --- |
| C01 | 기록한 episode를 `lerobot-replay`로 실행하고 종료, 이어서 agent로 B02의 지시 실행 | 두 구간 각각 전후 frame 비교 | 두 경로 모두 움직임이 영상에서 확인됨, 재연결 오류 없음 |
| C02 | 한쪽이 실행 중일 때 다른 쪽 시작 | 시작 기록, 실행 중인 쪽의 frame | 시작 단계에서 거부됨, 실행 중인 쪽의 동작에 영향 없음 |
| C03 | 두 경로에서 같은 한계 밖 목표 전송 | RTDE readback, 정지 위치 frame | 두 경로의 정지 위치가 동일 |
| C04 | 같은 자세에서 두 경로가 받는 관측 저장 | key, 단위, 카메라 frame 비교 | 모두 동일 |

- C01의 policy는 학습된 VLA가 없어도 확인할 수 있도록, 기록한 episode의 `lerobot-replay`로 대신할 수 있다.
- LLM agent가 학습된 VLA를 tool로 불러 쓰는 혼합 방식은 본 사양서의 범위 밖이다. SO-101 Bench에서 이 방식의 성공률이 85%로 가장 높았으므로 후속 과제로 둔다.

## 5. 미결정 사항과 위험

### 5.1 결정이 필요한 항목

- [ ] hand 카메라 안 A, B, C 중 선택
- [ ] VLA용 시연 수집 장치 선택
- [ ] agent에 쓸 LLM과 provider 선택
- [ ] 관절 한계, `max_relative_target`, servoJ 인자, agent 속도 상한의 현장 측정값 확정
- [ ] 작업 영역 box와 작업대 높이 확정
- [ ] agent 실행 기록을 LeRobotDataset으로도 남길지 여부

### 5.2 위험

| 위험 | 영향 | 대응 |
| --- | --- | --- |
| LeRobot 0.7.0에서 검증된 UR 사례 없음 | Robot class 규약이 참고 사례와 다를 수 있음 | A01과 A02를 가장 먼저 수행 |
| 125 Hz RTDE에서 20 Hz servoJ 미검증 | 추종이 끊기거나 떨릴 수 있음 | A02와 A03에서 측정, 필요하면 내부에서 125 Hz로 보간 |
| LLM 직접 제어의 UR 실물 사례 없음 | 성공률과 안전 특성을 예측할 수 없음 | B09로 기준선 측정, 속도를 낮게 시작 |
| 호출당 지연 10 s 이상 | 과제 소요 시간 증가 | 대기 중 정지 유지를 정상 동작으로 설계 |
| 충돌 검사 부재 | 주변 물체와 접촉 가능 | 작업 영역 검사, safety plane, 운영자 상주 |
| Inspect Robots와 LeRobot의 버전 변화 | adapter가 깨질 수 있음 | 세 package 버전을 고정, 버전 변경 시 B01부터 재검증 |
| API 비용 | 반복 실험 시 누적 | B09에서 token 수를 기록해 예산 산정 |

### 5.3 확인하지 못한 사항

- 참고 저장소의 코드는 읽기만 했고 실행하지 않았다.
- inspect-robots-so101의 문서에는 agent policy와의 조합이 적혀 있지 않다. 이 조합이 실물 SO-101에서 쓰였다는 것은 arXiv 2610.27350으로 확인했다.
- ur\_rtde의 servoJ가 `control_hz` 20에서 요구하는 시간 인자와 lookahead, gain의 적정값은 확인하지 못했다.
- Hand-E 동작 중 servo가 영향을 받지 않는다는 것은 통신 경로가 다르다는 점에서 나온 추정이다.
- inspect-robots 1.0.0과 0.60.0 사이의 변경 내용은 확인하지 못했다.

## 6. 참고 자료

모두 2026-12-01에 확인했다. 저장소는 코드를 내려받아 읽었고, 버전은 PyPI에서 조회했다.

| 구분 | 자료 | 쓰임 |
| --- | --- | --- |
| 기존 자산 | [coport-uni/URRobotController](https://github.com/coport-uni/URRobotController) | 하드웨어 driver |
| 기존 자산 | [coport-uni/FR5ControllerVLA](https://github.com/coport-uni/FR5ControllerVLA) | 카메라 설정, Robot class 구조, 교훈 목록 |
| LeRobot | [huggingface/lerobot](https://github.com/huggingface/lerobot) | 0.7.0 |
| LeRobot | [Bring Your Own Hardware](https://huggingface.co/docs/lerobot/integrate_hardware) | plugin 규약 |
| UR 연동 사례 | [F-Fer/lerobot\_ur5e\_gello](https://github.com/F-Fer/lerobot_ur5e_gello) | Robotiq gripper, plugin 3종 구성 |
| UR 연동 사례 | [Saurav1700/Lerobot\_Gello\_Ur5e](https://github.com/Saurav1700/Lerobot_Gello_Ur5e) | 시작 자세 검사, step 제한 |
| UR 연동 사례 | [scy-v/lerobot\_ur5e\_keyteleop](https://github.com/scy-v/lerobot_ur5e_keyteleop) | 키보드 조종, UR7e 지원 표기 |
| UR 연동 사례 | [DeleteAllAndRewrite/ur5\_lerobot\_7dim](https://github.com/DeleteAllAndRewrite/ur5_lerobot_7dim) | watchdog과 명령 timeout |
| UR 연동 사례 | [a-van-dam/ur5e\_lerobot](https://github.com/a-van-dam/ur5e_lerobot) | freedrive 기록 |
| agent 연동 | [robocurve/inspect-robots](https://github.com/robocurve/inspect-robots) | 1.0.0, agent plugin 0.30.0 |
| agent 연동 | [robocurve/inspect-robots-so101](https://github.com/robocurve/inspect-robots-so101) | adapter의 본보기 |
| agent 연동 | [BY571/ORAH](https://github.com/BY571/ORAH) | 경로 전체 안전 검사의 구조 |
| agent 연동 | [LeRobot PR #4828](https://github.com/huggingface/lerobot/pull/4828) | 설계 참고, 미채택 |
| 논문 | [SO-101 Bench, arXiv 2610.36420](https://arxiv.org/abs/2610.36420) | harness별 성공률 |
| 논문 | [Astranomy, NVIDIA](https://research.nvidia.com/labs/srl/projects/astranomy/) | action 표현별 성공률 |
| 논문 | [Runtime Safety Check, arXiv 2610.27350](https://arxiv.org/abs/2610.27350) | LLM 거부에 의존할 수 없다는 근거 |
| 논문 | [Has GPT-6-Astra Achieved Embodied Intelligence, arXiv 2610.22471](https://arxiv.org/abs/2610.22471) | 실물 과제 범주별 결과 |
