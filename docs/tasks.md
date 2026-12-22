# Released Task Shards, Leaderboard Rules & Official Evaluation

<p align="center">
  <img src="../assets/gallery.jpg" alt="EmbodiVerse Representative Task Gallery across 5 Domains" width="100%"/>
  <br>
  <em>Representative simulation tasks sampled across all five domains (<b>Engineering</b>, <b>Transport</b>, <b>Services</b>, <b>Agriculture</b>, and <b>Science</b>) across 1,000 tasks and 143 open-world embodiments.</em>
</p>

---

## 1. Released Task Shards — EmbodiVerse-100 (`98 Active Tasks` · `98 Embodiments`)

**EmbodiVerse-1K** spans **1,000 tasks across 143 open-world embodiments** (29 configuration groups) and **5 application domains** (*Engineering*, *Transport*, *Services*, *Agriculture*, and *Science*). **EmbodiVerse-100** provides **98 L1 tasks across 98 embodiments** via Hugging Face ([`MirroS-Lab/EmbodiVerse`](https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse)) using a **Shared Core + Per-Task Shard** layout (`embodiverse-core.tar.gz` + `tasks/<TaskID>.tar.gz`) for local interactive testing, policy integration, and self-evaluation. To schedule official Leaderboard evaluation, apply via the <a href="https://embodiverse.github.io/eval.html"><b>Official Evaluation Portal</b></a> or [Official Evaluation & Community](../README.md#-official-evaluation--community).

- **Engineering (`T1xx`)**: `39` tasks across `39` embodiments
- **Transport (`T2xx`)**: `28` tasks across `28` embodiments
- **Services (`T3xx`)**: `24` tasks across `24` embodiments
- **Agriculture (`T4xx`)**: `6` tasks across `6` embodiments
- **Science (`T5xx`)**: `1` task across `1` embodiment

Follow [Step 2: Download Tasks & Install Runtime](runtime-setup.md) and [Step 3: Launch Tasks & Record Video](running-tasks.md) (or the [README Quick Start](../README.md#-quick-start)) to download all available shards or individual shards, install the shared Isaac Sim + Newton + Blender runtime once, and switch between tasks with `ev_client.py start --task <TaskID>` or `console.py`.

| Task ID | Domain | Embodiment | Task | Shard Path |
| :--- | :--- | :--- | :--- | :--- |
| `E001-T201` | Transport | `E001` · Franka Panda | Scan Parcel Label | `tasks/E001-T201.tar.gz` |
| `E002-T301` | Services | `E002` · Franka Panda Cobot Pump | Retrieve Shelf Product | `tasks/E002-T301.tar.gz` |
| `E004-T302` | Services | `E004` · UR5e Shadow Hand | Draw Vertical Line | `tasks/E004-T302.tar.gz` |
| `E005-T302` | Services | `E005` · X Arm7 Aero Hand | Pour Water | `tasks/E005-T302.tar.gz` |
| `E006-T301` | Services | `E006` · KUKA Iiwa7 LEAP Hand | Tighten Light Bulb | `tasks/E006-T301.tar.gz` |
| `E007-T401` | Agriculture | `E007` · Franka Panda Allegro V5 | Spray Plant Leaves | `tasks/E007-T401.tar.gz` |
| `E008-T103` | Engineering | `E008` · Sphinx Hand | Insert D Peg | `tasks/E008-T103.tar.gz` |
| `E010-T104` | Engineering | `E010` · X Arm7 HASHI | Insert Peg | `tasks/E010-T104.tar.gz` |
| `E012-T102` | Engineering | `E012` · Franka Panda Spi Robs | Grasp Sleeve Behind Pipe | `tasks/E012-T102.tar.gz` |
| `E013-T302` | Services | `E013` · Rainbow RBY1 A | Load Dishwasher | `tasks/E013-T302.tar.gz` |
| `E014-T302` | Services | `E014` · ARXA Cone | Load Oven | `tasks/E014-T302.tar.gz` |
| `E015-T305` | Services | `E015` · Dual Arm Mobile Manipulator | Organize Desk Drawer | `tasks/E015-T305.tar.gz` |
| `E016-T301` | Services | `E016` · Hello Robot Stretch4 | Deliver Remote To Bedside Tray | `tasks/E016-T301.tar.gz` |
| `E017-T101` | Engineering | `E017` · Unitree B1 Z1 | Turn Valve Handwheel | `tasks/E017-T101.tar.gz` |
| `E018-T103` | Engineering | `E018` · Spot Arm | Retrieve Wrench | `tasks/E018-T103.tar.gz` |
| `E019-T301` | Services | `E019` · Microduck | Kick Ball Into Goal | `tasks/E019-T301.tar.gz` |
| `E020-T102` | Engineering | `E020` · Phantom X Hexapod | Cross Drainage Channel | `tasks/E020-T102.tar.gz` |
| `E021-T302` | Services | `E021` · Unitree G1 Dex3 | Load Dishwasher | `tasks/E021-T302.tar.gz` |
| `E022-T201` | Transport | `E022` · Unitree H2 Inspire | Lift Crate | `tasks/E022-T201.tar.gz` |
| `E024-T101` | Engineering | `E024` · Drill Pipe Handling System | Stage Pup Joint | `tasks/E024-T101.tar.gz` |
| `E025-T202` | Transport | `E025` · ABBIRB6700 | Sort Steel Billets | `tasks/E025-T202.tar.gz` |
| `E026-T105` | Engineering | `E026` · Juki AMS221 F | Sew S Curved Seam | `tasks/E026-T105.tar.gz` |
| `E029-T102` | Engineering | `E029` · Haas DT1 | Countersink Hole | `tasks/E029-T102.tar.gz` |
| `E030-T101` | Engineering | `E030` · Schmidt Servo Press616 | Press Fit Bearing | `tasks/E030-T101.tar.gz` |
| `E031-T204` | Transport | `E031` · Counterbalance Forklift | Deliver Pallet To Platform | `tasks/E031-T204.tar.gz` |
| `E032-T203` | Transport | `E032` · Kr AZ64431 | Turn And Park Semitrailer | `tasks/E032-T203.tar.gz` |
| `E033-T201` | Transport | `E033` · Vanderlande Bagload | Feed Baggage To Scanner | `tasks/E033-T201.tar.gz` |
| `E034-T202` | Transport | `E034` · Towbarless Aircraft Tractor | Push Back Aircraft | `tasks/E034-T202.tar.gz` |
| `E035-T202` | Transport | `E035` · Toyota RRE160 H | Retrieve Blocked Rack Pallet | `tasks/E035-T202.tar.gz` |
| `E036-T202` | Transport | `E036` · Toyota Turret Forklift | Rearrange Rack Pallets | `tasks/E036-T202.tar.gz` |
| `E037-T203` | Transport | `E037` · Combilift C4000 E | Exchange Clamp And Store Panel | `tasks/E037-T203.tar.gz` |
| `E038-T201` | Transport | `E038` · Manitou Telehandler | Deliver Pallet Across Barrier | `tasks/E038-T201.tar.gz` |
| `E039-T201` | Transport | `E039` · Automated Parking System | Store And Retrieve Cars | `tasks/E039-T201.tar.gz` |
| `E040-T201` | Transport | `E040` · Mecalux SCX | Retrieve Warehouse Pallet | `tasks/E040-T201.tar.gz` |
| `E041-T202` | Transport | `E041` · Branching Conveyor System | Clear Conveyor Jam | `tasks/E041-T202.tar.gz` |
| `E043-T202` | Transport | `E043` · Ship To Shore Crane | Load Ship Container | `tasks/E043-T202.tar.gz` |
| `E044-T202` | Transport | `E044` · Overhead Bridge Crane | Load Steel Plate | `tasks/E044-T202.tar.gz` |
| `E045-T202` | Transport | `E045` · Harbor Slewing Crane | Unload Bulk Cargo | `tasks/E045-T202.tar.gz` |
| `E046-T102` | Engineering | `E046` · Gantry Crane | Dose Concrete Into Mold | `tasks/E046-T102.tar.gz` |
| `E047-T202` | Transport | `E047` · Tower Crane | Deliver Basket Around Building | `tasks/E047-T202.tar.gz` |
| `E048-T101` | Engineering | `E048` · Truck Mounted Crane | Place Rooftop HVAC Unit | `tasks/E048-T101.tar.gz` |
| `E049-T101` | Engineering | `E049` · VMTCET200 | Load Stone Pile | `tasks/E049-T101.tar.gz` |
| `E050-T301` | Services | `E050` · Wheeled Demolition Robot | Sort Demolition Debris | `tasks/E050-T301.tar.gz` |
| `E051-T104` | Engineering | `E051` · Wheeled Breaker Carrier | Clear Debris With Blade | `tasks/E051-T104.tar.gz` |
| `E053-T201` | Transport | `E053` · Single Drum Road Roller | Board Transport Trailer | `tasks/E053-T201.tar.gz` |
| `E054-T201` | Transport | `E054` · Dump Truck | Deliver Aggregate To Bays | `tasks/E054-T201.tar.gz` |
| `E058-T101` | Engineering | `E058` · Vogele Super1800 Dash5 X | Pave Along Curb | `tasks/E058-T101.tar.gz` |
| `E059-T105` | Engineering | `E059` · Falcon100 | Relocate Traffic Cones | `tasks/E059-T105.tar.gz` |
| `E060-T102` | Engineering | `E060` · Built Robotics RPD35 | Drive Piles With Refusal Detection | `tasks/E060-T102.tar.gz` |
| `E061-T101` | Engineering | `E061` · Built Robotics RPS25 | Guide Pile Through Stabilizer | `tasks/E061-T101.tar.gz` |
| `E062-T102` | Engineering | `E062` · FBR Hadrian X | Lay Reinforced Masonry Courses | `tasks/E062-T102.tar.gz` |
| `E063-T102` | Engineering | `E063` · Hilti Jaibot | Drill Anchors Through Deck Openings | `tasks/E063-T102.tar.gz` |
| `E064-T101` | Engineering | `E064` · AES Maximo | Place Solar Modules | `tasks/E064-T101.tar.gz` |
| `E065-T102` | Engineering | `E065` · Okibo EG6 | Remove Paint From Veneer | `tasks/E065-T102.tar.gz` |
| `E066-T201` | Transport | `E066` · Smartlift SL608 HLE | Return Glass To Rack | `tasks/E066-T201.tar.gz` |
| `E067-T101` | Engineering | `E067` · Sandvik DS412i | Install Roof Bolt | `tasks/E067-T101.tar.gz` |
| `E069-T101` | Engineering | `E069` · Westinghouse Pegasys | Inspect Steam Generator Tubes | `tasks/E069-T101.tar.gz` |
| `E074-T301` | Services | `E074` · Heil Sentien ASL | Empty Waste Bin | `tasks/E074-T301.tar.gz` |
| `E075-T103` | Engineering | `E075` · Winch Snow Groomer | Set Ski Tracks | `tasks/E075-T103.tar.gz` |
| `E076-T101` | Engineering | `E076` · X Human Lingkong K3 | Clean Facade Glass | `tasks/E076-T101.tar.gz` |
| `E078-T404` | Agriculture | `E078` · Forestry Forwarder | Collect Scattered Logs | `tasks/E078-T404.tar.gz` |
| `E079-T401` | Agriculture | `E079` · Ponsse Scorpion King H7 | Fell Tree | `tasks/E079-T401.tar.gz` |
| `E080-T401` | Agriculture | `E080` · Woody1 Tree Climbing Pruner | Prune Selected Branch | `tasks/E080-T401.tar.gz` |
| `E083-T401` | Agriculture | `E083` · Ripe Robotics Eve Mk5 | Harvest Apples | `tasks/E083-T401.tar.gz` |
| `E084-T402` | Agriculture | `E084` · DFKI Shivaa | Harvest Blueberry | `tasks/E084-T402.tar.gz` |
| `E086-T301` | Services | `E086` · Mammotion Yuka Sweeper | Collect Fallen Leaves | `tasks/E086-T301.tar.gz` |
| `E087-T305` | Services | `E087` · DVRK Dual PSM | Transfer Needle Between Arms | `tasks/E087-T305.tar.gz` |
| `E089-T301` | Services | `E089` · Aescape Massage System | Massage Back | `tasks/E089-T301.tar.gz` |
| `E090-T302` | Services | `E090` · Toyota HSRB | Deliver Medicine Carton | `tasks/E090-T302.tar.gz` |
| `E091-T302` | Services | `E091` · ADA Wheelchair | Retrieve Flashlight From Drawer | `tasks/E091-T302.tar.gz` |
| `E093-T102` | Engineering | `E093` · Nordic Dino WB Electric | Clean Wing Leading Edge | `tasks/E093-T102.tar.gz` |
| `E094-T301` | Services | `E094` · Saros Z70 Inspired | Clear Cup And Clean Spill | `tasks/E094-T301.tar.gz` |
| `E096-T304` | Services | `E096` · Karcher CW3 | Wash Wheel Rims | `tasks/E096-T304.tar.gz` |
| `E097-T304` | Services | `E097` · Magirus M32 L | Position Basket Above Obstacles | `tasks/E097-T304.tar.gz` |
| `E098-T302` | Services | `E098` · Rosenbauer Panther6x6 Stinger54 | Extinguish Aircraft Engine Fire | `tasks/E098-T302.tar.gz` |
| `E099-T304` | Services | `E099` · Shark Colossus | Ventilate Building | `tasks/E099-T304.tar.gz` |
| `E102-T303` | Services | `E102` · Teodor EVO | Recover Vehicle Battery | `tasks/E102-T303.tar.gz` |
| `E103-T101` | Engineering | `E103` · Canadarm2 Dextre | Replace Equipment Module | `tasks/E103-T101.tar.gz` |
| `E106-T201` | Transport | `E106` · Astrobee Three Finger | Perch On Handrail | `tasks/E106-T201.tar.gz` |
| `E107-T102` | Engineering | `E107` · Lunar Excavator | Collect Regolith Mobile | `tasks/E107-T102.tar.gz` |
| `E112-T102` | Engineering | `E112` · NASAARMADAS | Install Solar Module | `tasks/E112-T102.tar.gz` |
| `E113-T505` | Science | `E113` · Apollo Lunar Module | Land In Facility Environment | `tasks/E113-T505.tar.gz` |
| `E120-T104` | Engineering | `E120` · Seaeye Falcon HLK43000 | Open And Prop Intake Grating | `tasks/E120-T104.tar.gz` |
| `E121-T302` | Services | `E121` · Clearbot Class3 | Clear Collection Intake | `tasks/E121-T302.tar.gz` |
| `E123-T101` | Engineering | `E123` · Erickson S64 E Air Crane | Install Tower Section | `tasks/E123-T101.tar.gz` |
| `E124-T201` | Transport | `E124` · M600 Spi Robs | Deliver Parts Bucket | `tasks/E124-T201.tar.gz` |
| `E125-T201` | Transport | `E125` · M600 Sling | Transport Sling Load | `tasks/E125-T201.tar.gz` |
| `E127-T101` | Engineering | `E127` · UMI On Air | Install And Activate Lamp | `tasks/E127-T101.tar.gz` |
| `E128-T103` | Engineering | `E128` · FA Hexa Viper X300 Vacuum | Apply Adhesive Patch | `tasks/E128-T103.tar.gz` |
| `E129-T201` | Transport | `E129` · M4 Morphobot | Deliver Cargo Across Trench | `tasks/E129-T201.tar.gz` |
| `E131-T103` | Engineering | `E131` · CMUHEBI Snake | Climb Pole By Wrapping | `tasks/E131-T103.tar.gz` |
| `E132-T102` | Engineering | `E132` · Olympus Jumping Robot | Jump Onto Platform | `tasks/E132-T102.tar.gz` |
| `E133-T203` | Transport | `E133` · Tesla Roadster Thruster Concept | Park Car Parallel To Curb | `tasks/E133-T203.tar.gz` |
| `E134-T101` | Engineering | `E134` · Doc Ock | Inspect Bridge Coating | `tasks/E134-T101.tar.gz` |
| `E135-T101` | Engineering | `E135` · Array Bot | Align Bar | `tasks/E135-T101.tar.gz` |
| `E136-T201` | Transport | `E136` · Handroid | Push Carton | `tasks/E136-T201.tar.gz` |
| `E137-T101` | Engineering | `E137` · Detachable Crawling Hand | Collect Fasteners | `tasks/E137-T101.tar.gz` |
| `E138-T201` | Transport | `E138` · Modular Foldable Surface | Transfer Carton | `tasks/E138-T201.tar.gz` |

### Updating E078-T404

In **Collect Scattered Logs** task version **1.1.0**, standing trees block the forwarder only at their main trunks. Branches and leaves remain visible. The empty forwarder now weighs 19,000 kg including cameras. The simulator and public URDF use the same chassis mass and inertia scaling.

The success criteria and time limits are unchanged. The physics changed, so report the task version with your results and rerun older attempts before comparing scores.

If the [shared runtime](runtime-setup.md) is already installed, run these commands from the directory containing `task_env` to update just this task and its manifest.

```bash
hf download MirroS-Lab/EmbodiVerse manifest.json tasks/E078-T404.tar.gz \
  --repo-type dataset --local-dir ./task_env
sudo python3 ./task_env/tooling/install_local.py
```

---

## 2. Leaderboard & Evaluation Protocol

The official <a href="https://embodiverse.github.io/leaderboard.html"><b>Interactive Leaderboard</b></a> reports verified model + agent harness performance across nominal and embodiment disruption conditions, including frontier baselines such as:

- **GPT-6 Astra** · Codex CLI (`xhigh` reasoning effort)
- **Claude Opus 5.5** · Claude Code (`xhigh` reasoning effort)
- **DeepSeek-V4.1-Flash** · Claude Code (`max` reasoning effort)
- **GLM-5.3-Flash** · Claude Code (`max` reasoning effort)

For any selected condition, the default **Common Completed Tasks** view ranks systems on the shared intersection of tasks completed with a definitive step-level physics `success` or `failure` verdict across all compared baselines:

$$\text{Success Rate} = \frac{\text{Succeeded Tasks in Shared Cohort}}{\text{Total Tasks in Shared Cohort}}$$

---

## 3. Applying for Official Cloud Evaluation

Once your agent or policy runs cleanly on **EmbodiVerse-100**, apply via the <a href="https://embodiverse.github.io/eval.html"><b>Official Evaluation Portal</b></a> or reach out via our [Official Evaluation & Community](../README.md#-official-evaluation--community) channels (`embodiversecommittee@gmail.com`) under one of three supported tracks:

1. **Model API**: Provide a stable HTTPS VLM/LLM endpoint (OpenAI-compatible Responses, Chat Completions, or Anthropic Messages with image & tool-calling support) to be evaluated under the official EmbodiVerse agent harness without uploading weights (**never paste secret API keys into the public form**—credentials are exchanged privately with the committee).
2. **Policy SDK**: Connect your remote policy service implementing the `describe → observe → image → act` contract to our scheduled GPU evaluation session.
3. **Repo / Docker / Checkpoint**: Submit a reproducible container image or checkpoint for committee-hosted execution on official GPU servers.

See [Licensing & Evaluation Rules](distribution.md) for official benchmark integrity and anti-gaming requirements.

[Python SDK & Video Recording](interface.md) · [Headless Servers & Browser Console](local.md) · [Back to README](../README.md)
