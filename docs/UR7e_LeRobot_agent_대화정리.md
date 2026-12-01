# UR7e LeRobot agent 연동: 대화 정리와 인계 사항

2026-12-01 기준. Claude Code에서 작업을 이어받기 위한 문서다. 함께 읽을 파일은 `UR7e_LeRobot_agent_개발사양서.md`이다.

## 1. 목표

UR7e 로봇 한 대에서 VLA policy와 LLM agent를 같은 LeRobot 플랫폼으로 다룬다.

| 순서 | 내용 | 검증 항목 |
| --- | --- | --- |
| 1부 | UR7e를 LeRobot Robot class로 연동 | A01부터 A11 |
| 2부 | LLM agent가 그 Robot의 `send_action`을 거쳐 로봇을 구동 | B01부터 B10 |
| 통합 | 두 경로가 같은 로봇을 번갈아 쓰는지 확인 | C01부터 C04 |

## 2. 사용자가 정한 원칙

아래 항목은 대화 중 사용자가 직접 정했다. 작업 중 임의로 바꾸지 않는다.

| 번호 | 원칙 |
| --- | --- |
| 1 | LeRobot은 0.7.0 최신 버전을 쓴다 |
| 2 | 기존 저장소의 plugin 구조만 본떠, URRobotController를 감싸는 LeRobot Robot class를 새로 만든다 |
| 3 | LLM은 목표 자세만 말하고 시간이나 궤적은 말하지 않는다 |
| 4 | harness가 목표를 속도 제한에 맞춰 waypoint로 보간한다 |
| 5 | 각 waypoint는 한계 검사를 거쳐 LeRobot Robot의 `send_action`으로 나간다 |
| 6 | LeRobot PR #4828은 검증되지 않았으므로 참고 자료로만 쓴다 |
| 7 | 모든 개발은 Python으로 한다 |
| 8 | ghost 시험이나 fake 시험은 하지 않는다. 실물 로봇 검증만 한다 |
| 9 | 각 단계에 검증 과정을 둔다. 예: joint 1을 10 degree 움직이고 카메라로 실제 움직임을 확인한다 |
| 10 | 파일을 작업하기 전에 백업을 만든다 |
| 11 | 파일은 삭제하지 않는다. 쓰지 않는 파일은 별도 폴더로 옮긴다 |

## 3. 확정된 구조

계층은 아래부터 다음 순서다.

1. UR7e work cell: UR7e, PolyScope 5.25.2, Robotiq Hand-E, wrist camera
2. URRobotController: 기존 하드웨어 driver
3. `ur7e_follower`: 새로 만드는 LeRobot Robot class. 한계 검사를 여기에 둔다
4. 진입 경로 두 개
   - LeRobot 도구: `lerobot-teleoperate`, `lerobot-record`, `lerobot-replay`, `lerobot-rollout`
   - Inspect Robots agent policy: 새로 만드는 `inspect_robots_ur7e` embodiment adapter를 거친다

새로 작성할 package는 다음과 같다.

| package | 등록 이름 | 단계 |
| --- | --- | --- |
| `lerobot_robot_ur7e` | `ur7e_follower` | 1부 |
| `lerobot_teleoperator_ur7e_keyboard` | `ur7e_keyboard` | 1부 |
| `lerobot_camera_robotiq_wrist` | `robotiq_wrist` | 1부, hand 카메라 안 B를 고를 때만 |
| `inspect_robots_ur7e` | `ur7e` | 2부 |

고정할 버전은 다음과 같다.

| 항목 | 버전 |
| --- | --- |
| LeRobot | 0.7.0 |
| Python | 3.12 |
| inspect-robots | 1.0.0 |
| inspect-robots-agent | 0.30.0 |
| ur_rtde | 1.5.6 이상, 기존 `pyproject.toml` 기준 |

## 4. 대화 중 바로잡은 내용

같은 실수를 반복하지 않도록 기록한다.

| 처음 설명 | 바로잡은 내용 |
| --- | --- |
| LeRobot 최신이 0.6이라고 설명 | PyPI 확인 결과 0.7.0이 최신이다 |
| LLM 경로가 `move_l`을 직접 호출하는 안 | 모든 명령이 `send_action`을 거치도록 변경했다 |
| LeRobot 없이 Inspect Robots만 쓰는 방향 | 목표가 같은 LeRobot 로봇에서 VLA와 agent를 함께 다루는 것이므로 LeRobot Robot class를 공통 기반으로 되돌렸다 |
| 선택지 label "C"가 C 언어로 읽힘 | 선택지 이름이었다. 전부 Python으로 개발한다 |
| mock 환경과 fake driver를 쓴 시험 항목 | 전부 삭제하고 실물 검증으로 바꿨다 |

## 5. 기존 저장소에서 확인한 사실

### 5.1 coport-uni/URRobotController

| 항목 | 내용 |
| --- | --- |
| 확인한 commit | `e21a1140`, branch `main`, 2026-08-18 |
| 주요 파일 | `URRobotController.py` 약 2100줄, `main.py`, `ToDo.md`, `LearnedPatterns.md`, `CLAUDE.md`, `claude_test/`, `docs/` |
| 이동 명령 | `move_j`, `move_l`, `move_j_ik`, `stop`, `wait_motion_done` |
| 없는 기능 | servoJ, servoStop, watchdog, 보호 정지 해제 |
| IK | `getInverseKinematics`와 `getForwardKinematics`를 내부에서 호출하는 코드가 1131행과 1137행 부근에 있다. 공개 method는 없다 |
| gripper | Hand-E, socket 포트 63352, 끝 위치 값 3과 249 |
| 카메라 | wrist camera HTTP 포트 4242, 약 6.8 fps |
| 현장 설정 | `polyscope_x=False`, `use_ext_urcap=False`, `rtde_frequency=125.0`, 기본 IP 192.168.1.238 |
| lint | Ruff, `line-length = 80`, select `E,F,W,I,UP,B` |

`LearnedPatterns.md`에서 이번 작업과 관련된 항목은 다음과 같다.

- ur_rtde의 output register는 12부터 19만 쓸 수 있다.
- receive interface가 끊긴 객체를 돌려줄 수 있다. `isConnected()`를 확인하고 재시도한다.
- Hand-E는 `STA 3`을 기다린 뒤 `GTO`를 보낸다.
- PolyScope 5.14 이상은 eth0 포트를 기본으로 닫는다. controller 방화벽 설정이 필요하다.

### 5.2 coport-uni/FR5ControllerVLA

| 항목 | 내용 |
| --- | --- |
| 기반 | LeRobot 0.5.1 fork, Python 3.12 이상 |
| 가져올 것 | RTSP 카메라 구성: `1__setup_camera.sh`, `rtsp_to_v4l2_teardown.sh`, `goto_preset_all_ipcamera.py` |
| 제외할 것 | RealSense hand 카메라 |
| 유지할 규약 | 관측 key `jointN.pos` degree와 `gripper.pos`, `control_hz` 20, 카메라 key `top_left`, `top_right`, 640 × 480, 20 fps |
| 주의 | `1__setup_camera.sh`에 카메라 계정 정보가 그대로 들어 있다. 옮길 때 환경 파일로 분리하고 commit하지 않는다 |

참고할 교훈 번호는 G1 짧은 카메라 key, G6 설정 전 teardown, G8과 G9 gripper worker, G11 읽기 실패 시 마지막 값 반환, G15 사람이 시야에 있을 때 움직임 판정 금지, Q24 patch 정합으로 시점 측정이다.

## 6. URRobotController 보강 작업의 현재 상태

사용자 요청은 "필요하다면 URRobotController를 업데이트하고 이를 해당 레포에도 PR해줘"였다.

| 항목 | 상태 |
| --- | --- |
| 보강 필요 여부 | 필요하다. servoJ 경로가 없다 |
| 코드 변경 | 하지 않았다 |
| branch, commit, push, PR | 하지 않았다 |
| GitHub issue | 만들지 않았다 |
| `ToDo.md` | 추가하지 않았다. 아래 초안이 사용자 확인을 기다린다 |

멈춘 이유는 저장소의 `CLAUDE.md` 규칙이다.

| 조항 | 내용 |
| --- | --- |
| 4절 | 작업 전에 `ToDo.md`를 쓰고 사용자 확인을 받은 뒤 `gh issue create`를 한다 |
| 5.1절 | 모션 제어 코드는 운영자가 있는 상태에서 실물로 실행하기 전에는 commit, push, PR을 하지 않는다 |
| 5.1절 | 미검증 branch는 로컬에만 둘 수 있다. 크기나 급함을 이유로 한 예외는 없다 |
| 5.1절 5항 | 로봇을 움직이는 실행은 스스로 시작하지 않는다. 묻고, 확인을 기다린다 |
| 2절 | 코드 주석, docstring, commit, issue, PR, 문서는 영어로 쓴다 |
| 7절 | Serena, Context7, Fetch MCP server를 쓴다. ur_rtde의 interface는 기억이 아닌 문서로 확인한다 |
| 9절 | `ToDo.md` 작성 전에 `LearnedPatterns.md`의 관련 절을 읽고 `(see LP §X)`로 인용한다 |

확인을 기다리는 `ToDo.md` 초안은 다음과 같다. 기존 항목 아래에 덧붙이며, 기존 내용은 고치지 않는다.

```
## Task 4 — Add a servo path for LeRobot integration

Request: extend URRobotController so a LeRobot Robot class
can stream joint targets at a fixed rate.

- [ ] servo_j(q, time, lookahead, gain) over ur_rtde servoJ
- [ ] servo_stop() with deceleration
- [ ] Command watchdog: stop the servo after
      command_timeout_s without a new target
- [ ] unlock_protective_stop() over the Dashboard server
- [ ] Public inverse_kinematics() and forward_kinematics()
- [ ] Latest-wins gripper worker thread
- [ ] claude_test/verify_servo_joint1.py: hold 60 s, move
      joint 1 by 10 deg and back, compare camera frames
      before, after and on return (see LP §3, §5)
- [ ] Hardware verification on 192.168.1.238, operator present
- [ ] PR with the real console output in Testing
```

사용자에게 물은 두 가지가 아직 답을 받지 못했다.

1. 위 `ToDo.md` 초안으로 진행해도 되는지
2. 실물 검증을 어떤 방식으로 할지. Claude Code를 로봇 PC에서 실행하면 그 자리에서 운영자 확인을 받고 실행할 수 있다

## 7. LLM 연결

| 항목 | 내용 |
| --- | --- |
| provider | Anthropic |
| 환경 변수 | `ANTHROPIC_API_KEY`. 작업 폴더의 `.env`에 두면 `inspect-robots` CLI가 자동으로 읽는다 |
| 모델 지정 | `-P model=anthropic/<model id>` |
| 모델 조건 | tool calling과 이미지 입력 지원 |
| 호출 상한 | trial 1회당 기본 100회, `-P max_llm_calls`로 조정 |
| 실행 명령 | `inspect-robots "지시문" --policy agent -P model=<provider/model> -P images=on_demand --embodiment ur7e` |

2026-12-01에 클라우드 작업 공간에서 key를 시험했다.

| 시험 | 결과 |
| --- | --- |
| `/v1/models` | 정상 응답, `claude-fable-5-2`와 `claude-haiku-5-5` 확인 |
| `/v1/messages`, `claude-haiku-5-5` | HTTP 200, 입력 14 token, 출력 4 token |

- key 값은 이 문서에 적지 않았다. 로봇 PC의 `.env`에 직접 넣는다.
- key가 채팅 기록에 평문으로 남았으므로 검증이 끝나면 폐기하고 새로 발급한다.
- 로봇 PC의 네트워크 경로, tool calling, 이미지 전송은 확인하지 않았다. B01에서 확인한다.
- B01부터 B10에 쓸 모델은 정하지 않았다.

## 8. 검증 방식 요약

- 25개 항목 전부 실물 UR7e에서 수행한다. 상세 표는 사양서 2.7절, 3.6절, 4장에 있다.
- 동작 전후의 외부 카메라 frame 차이를 임계값과 비교하고, RTDE readback을 함께 본다.
- 임계값은 A02에서 정지 상태의 frame 차이를 재서 정한다.
- A03이 1부의 기준 항목이다. joint 1을 10 degree 이동하고 복귀한다.
- B02가 2부의 기준 항목이다. 지시문 `joint 1을 10 degree 돌려라`로 같은 확인을 한다.
- B09는 합격 기준 없이 강체 pick-and-place 10회의 기준선을 기록한다.
- 현재 25개 항목 중 수행한 것은 없다.

## 9. 권장 작업 순서

1. `ToDo.md` 초안과 실물 검증 방식을 사용자에게 확인받는다.
2. `gh issue create` 뒤 `feature/servo-path` 같은 이름의 branch를 `main`에서 만든다.
3. Context7로 ur_rtde의 `servoJ`, `servoStop`, `setWatchdog` 인자를 확인한다.
4. URRobotController에 사양서 2.3절의 항목을 추가한다.
5. `claude_test/verify_servo_joint1.py`를 작성하고 `claude_test/README.md`에 행을 추가한다.
6. 운영자 확인 뒤 실물에서 A02와 A03에 해당하는 실행을 하고 콘솔 출력을 보관한다.
7. `ruff check`와 `ruff format --check`를 통과시킨 뒤 commit, push, PR을 한다. PR의 Testing 절에 실제 출력을 붙인다.
8. `lerobot_robot_ur7e` package를 만들고 A01부터 A11을 수행한다.
9. `inspect_robots_ur7e` adapter를 만들고 B01부터 B10을 수행한다.
10. C01부터 C04를 수행한다.

## 10. 미결정 사항

- hand 카메라 안 A, B, C 중 선택
- VLA용 시연 수집 장치: GELLO, SpaceMouse, freedrive, VR controller 중 선택
- agent에 쓸 모델
- 관절 한계, `max_relative_target`, `max_start_error`, servoJ의 lookahead와 gain, agent 속도 상한의 현장 측정값
- 작업 영역 box와 작업대 높이
- agent 실행 기록을 LeRobotDataset으로도 남길지 여부
- 새 package 세 개를 둘 저장소. 대화에서 정하지 않았다

## 11. 확인하지 못한 사항

- 참고 저장소의 코드는 읽기만 했고 실행하지 않았다.
- LeRobot 0.7.0에서 UR 로봇을 검증한 공개 사례는 찾지 못했다.
- 125 Hz RTDE에서 20 Hz로 servoJ를 호출할 때의 추종 품질은 측정하지 않았다.
- Hand-E 동작이 servo에 영향을 주지 않는다는 것은 통신 경로가 다르다는 점에서 나온 추정이다.
- inspect-robots 0.60.0과 1.0.0 사이의 변경 내용은 확인하지 못했다.
- LLM이 UR 로봇을 직접 제어한 실물 사례는 찾지 못했다. 확인된 사례는 SO-101이다.
- `blv-o/lerobot-ur-plugin` 저장소는 접근하지 못해 내용을 확인하지 못했다.
- 사양서의 안전 장치 7층과 agent 제어 loop 7단계는 그림에만 있어 Markdown에 옮기지 못했다. 원본 문서에서 확인한다.

## 12. 참고한 연구 수치

| 출처 | 수치 |
| --- | --- |
| Astranomy, NVIDIA | Direct 66.3%, Agentic 74.8%, Orchestrated 66.5%. end-effector 목표 72.7%, joint 목표 48.7%. 시뮬레이션 결과 |
| SO-101 Bench, arXiv 2610.36420 | harness 구성에 따라 35%, 67%, 85% |
| Runtime Safety Check, arXiv 2610.27350 | 위험 지시 15회 중 거부 0회 |
| arXiv 2610.22471 | 강체 pick-and-place 18회 중 17회 성공 |
| GPT-as-Policy | Direct 26%, Hybrid 48% |

## 13. 그 밖에 한 일

- 예약 작업 "Daily agentic robotics paper digest"를 만들었다. 매일 07:57 KST에 실행되며, 기존 "Daily vla paper digest"를 본떴다.

## 14. 링크

| 항목 | 주소 |
| --- | --- |
| 개발사양서 원본 | https://claude.ai/artifact/Pba1vB5ztdMHDHdrtrVAky |
| URRobotController | https://github.com/coport-uni/URRobotController |
| FR5ControllerVLA | https://github.com/coport-uni/FR5ControllerVLA |
| LeRobot | https://github.com/huggingface/lerobot |
| LeRobot PR #4828 | https://github.com/huggingface/lerobot/pull/4828 |
| Inspect Robots | https://github.com/robocurve/inspect-robots |
| inspect-robots-so101 | https://github.com/robocurve/inspect-robots-so101 |
| ORAH | https://github.com/BY571/ORAH |
