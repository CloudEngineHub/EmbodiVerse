<div align="center">

<img src="assets/logos/embodiverse-banner.png" alt="EmbodiVerse" width="100%"/>

<p align="center">
  <a href='https://arxiv.org/abs/2612.04362'><img src='https://img.shields.io/badge/arXiv-2612.04362-b31b1b.svg'></a>
  <a href="https://embodiverse.github.io/"><img src="assets/badges/webpage.svg" alt="Webpage"/></a>
  <a href="https://embodiverse.github.io/docs.html"><img src="assets/badges/documentation.svg" alt="Documentation"/></a>
  <a href="https://embodiverse.github.io/leaderboard-100.html"><img src="assets/badges/leaderboard.svg" alt="Leaderboard"/></a>
  <a href="https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse"><img src="assets/badges/hugging-face-tasks.svg" alt="Hugging Face Tasks"/></a>
  <a href="#-quick-start"><img src="assets/badges/quick-start.svg" alt="Quick Start"/></a>
  <a href="#-official-evaluation--community"><img src="assets/badges/community.svg" alt="Community"/></a>
</p>

<p align="center">
  <img src="assets/teaser.jpg" alt="EmbodiVerse Teaser" width="100%"/>
  <br>
  <b>EmbodiVerse</b> spans a broad spectrum of open-world embodiments and practical physical tasks.</em> 
</p>

</div>



## 🔥 News
- **[2026/12]** — Release the EmbodiVerse [technical report](https://arxiv.org/abs/2612.04362) and [project page](https://embodiverse.github.io).
- **[2026/12]** — Release evaluation tool `embodiverse-client` here and **EmbodiVerse-100** subset on [Hugging Face](https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse).



## ✨ Highlights

- 🌍 **Open-World Diversity** — **1,000 tasks** spanning **143 embodiments**, from research arms, dexterous hands, and humanoids to cranes, crop harvesters, surgical systems, and underwater and orbital robots. Every task is derived from a real-world scenario and rebuilt through a real-to-sim pipeline with **Newton** physics and **NVIDIA Isaac Sim** rendering.
- 📦 **Open-Source EmbodiVerse-100** — A compact **100-task** set covering **100 embodiments**, released on [Hugging Face](https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse) together with the `embodiverse-client` SDK so the community can run, reproduce, and compare models on the same tasks locally.
- 🔌 **Unified Interface, Harnesses & Verified Evaluation** — One observation–action contract for **VLM/LLM Agents, VLAs, WAMs, and RL/IL policies** through direct, code, or policy control, with built-in support for evaluating **agent harnesses** (e.g., Claude Code, Codex CLI), step-level physics verification, rollout MP4 replays, and a multi-harness public leaderboard.

<!-- task-gallery:start -->
<p align="center">
  <a href="https://embodiverse.github.io/"><img src="assets/task-gallery/task-carousel.webp" alt="EmbodiVerse task gallery: Stool Assembly, Assisted Feeding, Dishwasher Loading, Can Disposal, Vehicle Assembly, Container Unloading, Log Loading, Needle Handover, Spill Cleanup, Module Replacement, Litter Collection, Valve Turning, Bucket Delivery" width="100%"/></a>
</p>


## 🚀 Quick Start

Run **EmbodiVerse-100** (**100 tasks across 100 embodiments** on [`MirroS-Lab/EmbodiVerse`](https://huggingface.co/datasets/MirroS-Lab/EmbodiVerse)) locally on Ubuntu + NVIDIA RTX GPU.

### 🤖 Setup with Your AI Agent (Recommended)

Run commands on your Ubuntu + NVIDIA RTX GPU machine:

```bash
git clone https://github.com/MirroS-Lab/EmbodiVerse.git embodiverse-client && cd embodiverse-client
```

Open your coding agent (Claude Code, Codex, Gemini CLI, etc.) in this directory, and run our setup skill ([`SKILL.md`](skills/embodiverse-quickstart/SKILL.md)) with following prompt:


```text
Follow `skills/embodiverse-quickstart/SKILL.md` to set up EmbodiVerse and run a live GPU rollout.
```


### 📖 Manual Setup

Manually install by following steps:

1. **[Install SDK & Check](docs/installation.md)** — prerequisites, client install, CPU protocol check
2. **[Download Tasks & Install Runtime](docs/runtime-setup.md)** — fetch tasks, install Isaac Sim + Newton + Blender
3. **[Launch GPU Task & Record Video](docs/running-tasks.md)** — start via CLI or browser console, save rollout video
4. **[Plug In Your Agent / Policy](docs/interface.md)** — connect VLM/VLA/WAM/RL policies via client



## 💬 Official Evaluation & Community

After testing your model or policy locally on **EmbodiVerse-100**, submit an application via the <a href="https://embodiverse.github.io/eval.html"><b>Official Evaluation Portal</b></a> or contact us through the channels below ([Feishu](https://applink.feishu.cn/client/chat/chatter/add_by_link?link_token=59bn045c-58c4-4a3a-898a-7609e2dbc1eb), [Discord](https://discord.gg/Pf3vG6BSgm) or Wechat) to schedule official evaluation for Leaderboard inclusion:

<p align="center">
  <img src="assets/logos/feishu-group-qr.png" alt="EmbodiVerse Official Evaluation Feishu Group" height="260"/>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://discord.gg/Pf3vG6BSgm"><img src="assets/logos/discord-group-qr.png" alt="EmbodiVerse Discord Community Invitation" height="260"/></a>
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <a href="https://embodiverse.github.io/eval.html#wechat-qr-img"><img src="https://embodiverse.github.io/media/images/wechat-group-qr.png" alt="EmbodiVerse WeChat Community Group" height="260"/></a>
</p>

<p align="center">
  <b>Official Email</b>: <a href="mailto:embodiversecommittee@gmail.com"><code>embodiversecommittee@gmail.com</code></a>
</p>



## 📝 Citation

If you use **EmbodiVerse** in your research or benchmark comparisons, please cite:

```bibtex
@article{mirros2026embodiverse,
  title   = {{EmbodiVerse}: Benchmarking General Physical Intelligence for Open-World Embodiments},
  author  = {EmbodiVerse Team},
  journal = {arXiv preprint arXiv:2612.04362},
  year    = {2026}
}
```



## 📖 Acknowledgements

EmbodiVerse builds upon high-fidelity simulation engines:
- **NVIDIA Isaac Sim 5.1** for physically based RTX rendering and USD scene composition;
- **Newton Multi-Physics Engine** for coupled rigid-body, cable, granular, and deformable contact dynamics.



## 🏫 Affiliations

<p align="center">
  <img src="assets/logos/affiliations/affiliations.png" alt="Affiliations: MirroS; NVIDIA; Allen Institute for AI; University of California, Berkeley; Massachusetts Institute of Technology; EPFL; ETH Zurich; KTH Royal Institute of Technology; Nanyang Technological University, Singapore; University of Washington; Technical University of Munich; Duke-NUS Medical School; Princeton University; New York University; Zhejiang University; University of North Carolina at Chapel Hill; Eastern Institute of Technology, Ningbo; University of Pennsylvania; Technical University of Darmstadt; Tsinghua University; Peking University; Stanford University; Carnegie Mellon University" width="100%"/>
</p>

Contributors &amp; partners from **MirroS**, **NVIDIA**, **Allen Institute for AI**, **University of California, Berkeley**, **Massachusetts Institute of Technology**, **EPFL**, **ETH Zurich**, **KTH Royal Institute of Technology**, **Nanyang Technological University, Singapore**, **University of Washington**, **Technical University of Munich**, **Duke-NUS Medical School**, **Princeton University**, **New York University**, **Zhejiang University**, **University of North Carolina at Chapel Hill**, **Eastern Institute of Technology, Ningbo**, **University of Pennsylvania**, **Technical University of Darmstadt**, **Tsinghua University**, **Peking University**, **Stanford University**, and **Carnegie Mellon University**.



## ⚖️ License

This repository uses a dual code-and-asset licensing model:
- **Client SDK, Examples & Documentation**: Governed by [`LICENSE`](LICENSE) for academic research, benchmarking, and evaluation with EmbodiVerse.
- **Task Packages & 3D Assets**: Simulation USD scenes, robot descriptions, and verifier packages are governed separately by their per-package provenance manifests and [`docs/distribution.md`](docs/distribution.md).
