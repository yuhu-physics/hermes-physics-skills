# Hermes starter skills for physics work

Shared by Yu Hu (LBNL).

Six skills for using the Hermes agent for physics work on LRC / NERSC /
BNL SDCC, plus two guides. Personal paths, usernames and accounts were
replaced by placeholders such as <USER>, <ACCOUNT>, <PROJECT_DIR>.

## Skills

```
  devops/hpc-cluster-access              run the agent locally and work on LRC, NERSC and
                                         BNL SDCC (STAR/EIC) through persistent SSH
                                         tunnels; Slurm, QoS, Globus, common pitfalls
  data-science/hpc-job-submission-and-analysis
                                         submit/chain/monitor productions, merge and
                                         validate ROOT output, statistics pitfalls
  productivity/project-session-log       per-project README + append-only daily session
                                         logs so new chats recover context
  productivity/time-aware-project-recall "what did we do yesterday?" -> resolve the date,
                                         search project logs, then session history
  research/physics-analysis-note-writing LaTeX analysis note / QA report structure and
                                         build checks
  software-development/gpu-accelerating-physics-models
                                         speed up a simulation chain without losing trust
                                         in it: measure/profile, same-model vs new-model,
                                         route per stage (I/O fixes, output-identical CPU
                                         optimisation, faithful GPU port with CPU twin,
                                         event parallelism), parallelism test for
                                         time-ordered codes, validation ladder, review,
                                         production hygiene, sharing back with authors
```

## Guides (not skills; for later, once you are comfortable with Hermes)

```
  guides/hermes-hub-tmux/README.md       run Hermes on one machine inside tmux and attach
                                         from your other machines, with mouse scrolling
                                         and copy/paste that works across machines.
                                         Hand it to your agent: "follow this guide to set
                                         up <hub> and <client>".
  guides/research-newspaper/README.md    daily arXiv digest e-mailed to you, written by a
                                         Hermes scheduled job: collector + history,
                                         Gmail sender, topic template (placeholders),
                                         job prompt, and a sample of the e-mail format
                                         (example/email_preview.html).
```

## Tutorials

```
  tutorials/ai-agents-for-physics/       entry-level tutorial (slides, PDF): what an AI
                                         coding agent is, install Claude Code, then a
                                         hands-on UrQMD / PYTHIA / ePIC track
```

## Install

```bash
git clone https://github.com/yuhu-physics/hermes-physics-skills.git
cd hermes-physics-skills
mkdir -p ~/.hermes/skills
cp -r devops data-science productivity research software-development ~/.hermes/skills/
```

Copy only the category folders you want, keeping the category folder
(e.g. `cp -r devops ~/.hermes/skills/`). Don't copy `guides/` into
`~/.hermes/skills`; hand a guide to your agent instead.

To update later: `git pull`, then copy again (compare first if you edited a skill).

Or just ask your Hermes agent: "Install the skills from
https://github.com/yuhu-physics/hermes-physics-skills into ~/.hermes/skills,
compare with any skills of the same name first."

If a skill with the same name already exists, compare before overwriting.
Check they load: start `hermes` and run /skills, or ask "list my skills".

## First steps

1. Edit the placeholders in devops/hpc-cluster-access/SKILL.md (ssh config blocks)
   with your own usernames.
2. Choose where your project logs live and tell Hermes once, e.g.
   "Remember: project logs are in ~/project_log/<project>/ (project-session-log skill)."
3. Each morning: renew the LRC cert / log in to NERSC or SDCC yourself, then let
   the agent work.

These are starting points: edit them freely. Hermes also improves skills itself
when you correct it.

## License

MIT (see LICENSE). Use, copy and adapt freely.
