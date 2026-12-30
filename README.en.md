# D3D Modeling Process

[한국어](README.md) · **English**

**D3D Modeling Process is a Blender workflow for building parts from artwork, photos and drawings and checking one assembled model from multiple views.** A single image is enough to start. The report identifies unobserved angles.

## Animated full-body delivery

New rigged human characters default to seven saved actions in both BLEND and GLB. [The delivery guide](docs/ACTIVE_DELIVERY.md) covers one-piece bodies and separate heads. The viewer also offers finger and grasp tests. Their corrective offsets apply only in the viewer. Run `python -B -m tools delivery-trial JOB_ID` for a separate review of a compatible delivery while keeping the current model intact. See the [validation scope](validation/active_delivery.md).

## Full-body pilot

The [pilot workflow](docs/FULL_BODY_PILOT.md) joins an approved head to an existing body while preserving its rig and the mapping to each source surface. It checks both eyelids, the neck, garment support, raised arms and foot contact. Detailed shape variants focus on the face and on parts with repeated deformation issues. Prior deliveries stay separate.

The 1.7 pilot and six subsequent characters drew on the [Hitori head study](references/hitori_head.md). Its [head and research files](bases/studies/hitori_head/README.md) document one approach. Future artists and AI systems may skip it, borrow parts, or retire it when a better approach is available.

The pilot viewer supports a hopping greeting, deeper stretches and a shoes-off view with socks. A 40-second highlight film includes the greeting and selected yoga poses. [Verification scope](validation/full_body.md)

## Movable eyes in the 1.7 workflow

New rigged characters declare eye motion or explain why their eyes are fixed. [Eye setup](docs/EYES.md) covers joint centers, rigid globes, eyelids and gaze ranges. The GLB check combines gaze extremes with blinks. Published assets with enabled gaze include an offline control page linked from the model home. Earlier deliveries remain intact. [Verification and limits](validation/gaze.md)

[Expression checks](docs/GAZE_CROSS.md) combine gaze, blinks and supported mouth movements with nearby accessories. Optional articulated brows follow the forehead and expose separate inner and outer controls. The inspection view can show the same pose from 45° and 90° beside the main camera. Missing roles and unmeasured lip contacts are identified in the results.

## Full-body review

[Movement review](docs/MOVEMENT.md) covers walking, sitting and standing, running, jumping, a two-part shuffle and the original greeting. [Yoga checks](docs/YOGA.md) add neck motion, steady forward gaze, arm rotation, twists, lunges and balance. The offline viewer compares the dressed figure and the base at the same frame. The original 25-second film pairs a full turn and the six shorter actions with a synchronized close-up of the face.

## 1.7 · Building one face across static views

Keep the existing reference sheets. Compare the base, cheek transition, lip support and a restrained combination on the same mesh. Inspect shared landmarks, the side profile and oblique views before and after finishing. Optional tests distinguish lip contact from tension, bone placement from surface changes, and clothing visibility from body morphs. The pipeline continues to deliver a standard BLEND and GLB without extra model weights.

[Setup and use](docs/SCULPT.md) · [Geometry helpers](references/sculpt.md) · [Roadmap](audit_roadmap.md) · [Sources, scope and verification](validation/sculpt.md)

### Continuing the 1.6 workflow

Character jobs start in illustration mode. Keep the defining features of the source while comparing four viable shapes that differ in the area under review. Check attached features, lip closure, body changes and the final GLB. The review includes eight full-body angles, seven face angles and an additional view withheld from selection.

[Setup and examples](docs/FORM.md) · [Candidate selection](docs/CANDIDATES.md) · [Roadmap](audit_roadmap.md) · [Technical verification](validation/form.md)

## Find and restore reusable tools

Start with the [tool catalog](tools/README.md) and [reference guide](references/README.md). Search with `python -B -m tools list`. After cloning, install the [external prerequisites](references/dependencies.md), then run the following commands from the repository root.

```powershell
python -B -m tools check --require-git
python -B -m tools restore
python -B pipeline.py doctor
```

## Model folders and shape candidates

Open **`models/<subject>/Start.html`** to review the latest delivery. The editable `.blend` and exchange `.glb` sit beside it. Deliverable previews live in `Preview/`. Sources and revisions stay in `projects/<subject>/`.

New character jobs compare four facial shapes from one base. The artist can use the same procedure on any troublesome part, including a finger region within a body mesh or a separate ornament. Review the locked reference views, intermediate angles and available expressions before revealing the measurements. Select one shape, keep all on hold, expand the set or switch the selection. A change starts a new review at the stage that creates the mesh. Earlier delivery folders keep their original verification rules.

[Usage and settings](docs/CANDIDATES.md) · [Delivery](docs/10-delivery.md) · [Verification scope](validation/candidates.md)

## What you need

[Local GLB inspection](docs/APPEARANCE.md) includes full turns, face and neck close-ups, morph checks and before-and-after comparisons. For new final assemblies and optional diagnostics of existing deliveries, use Node.js, npm and a WebGL 2 browser such as Chrome or Edge. Codex runs `python -B pipeline.py render-setup` for the project and checks `appearance.ready` in `doctor`. Existing approvals keep their original verification path. See the [setup guide](BUILD_GUIDE.md) and [validation record](validation/form.md).

1. **An AI image generator** — To create new references, we recommend [Nano Banana 3](https://blog.google/innovation-and-ai/models-and-research/google-labs/google-flow-nano-banana-3/) in [Google Flow](https://labs.google/fx/tools/flow). You can also use photos or drawings you already have.
2. **[Blender 5.x](https://www.blender.org/download/)** — You can use the latest 5.x release. We tested **5.2.1 LTS** with this project. For other versions, run the environment check below first.
3. **[Codex](https://developers.openai.com/codex/)** — Detailed modeling and repeated render reviews **may exceed your ChatGPT Plus usage allowance**. Usage depends on the model and the scope of the task. See [Codex usage limits](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan).
4. **[MCP for Blender](https://pypi.org/project/blender-mcp/1.9.1/) for Codex** — To match the Codex configuration used here, register `blender-mcp==1.9.1` under the server name `blender`. This lets Codex interact with a running Blender session. The standard pipeline starts a separate background instance of Blender and can run without an MCP connection.

### Set up Blender MCP

For a new installation, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and the [Codex CLI](https://developers.openai.com/codex/cli/), then run the commands below. Use the same package version for the server and the Blender add-on. If you already have a configuration, check it first with `codex mcp get blender`.

```sh
codex mcp add blender -- uvx --from blender-mcp==1.9.1 blender-mcp
uvx --from blender-mcp==1.9.1 blender-mcp install-addon
```

In Blender, open **Edit → Preferences → Add-ons** and enable **MCP for Blender**. In the 3D viewport, press `N` to open the sidebar, then select **MCP for Blender**. If it is disconnected, click **Connect to MCP server**. See the [Codex MCP setup guide](https://developers.openai.com/codex/mcp/) for more options.

## How to use D3D Modeling Process

1. **Gather the original artwork and any helpful references.** You can start with one image. The [prompt guide](refrence_picture_source_prompt_guild.md) gives examples for preparing additional reference views.

   **Sheet 1 · Color model sheet** — Show the dressed character with accessories and a separate hairless head from the front, side, back, and top.

   [![Four full-body views of a character wearing glasses and a school uniform, alongside four enlarged head views](docs/examples/Anime_character.jpg)](docs/examples/Anime_character.jpg)

   **Optional · Gray articulated mannequin** — Use it when it adds information about the body or hidden joints. Check the pose, proportions and support height against the main artwork.

   [![Four views of a gray mannequin showing the same character’s body proportions and joint positions](docs/examples/Anime_character_doll.jpg)](docs/examples/Anime_character_doll.jpg)

2. **Create an empty folder and clone the repository.** Open a terminal in that folder and run the following command. The trailing dot (`.`) tells Git to clone directly into the current folder.

   ```sh
   git clone https://github.com/Yupkidangju/D3D_Modeling_Process.git .
   ```

3. **Open the cloned folder as a project in Codex.** Choose the folder that contains `AGENTS.md` and `pipeline.py` at the top level.

4. **Start a new session in that project** and attach the available reference images.

5. **Ask Codex to build the model.** Replace `XXX` with the character’s name.

   > Please make a 3D model of XXX.

6. **Review the finished model.** Open `models/<subject>/Start.html` to view the preview and reference comparison. It also links to a 3D viewer or portable ZIP when available. Request any changes in the same session.

7. **Keep follow-up requests short.** Just name the part that looks off and describe what you notice.

   > The face looks awkward and the head shape seems off. Please check them again.

8. **Recommended settings** — We recommend **Astra 6.3** with **Persistent** mode for modeling and repeated reviews.

You don’t need the original project, previous conversations, extra skills, or an existing model. You can also start with one image. Codex will note any views it couldn’t verify. If different references should guide different parts, you can add a little more detail.

> Use the color sheet for the head and clothing, and the gray mannequin for the body. Keep the clothes and accessories separately editable and rig the joints for movement. After assembly, compare each view with the original artwork.

### Check the project environment

Install **Python 3.11 or later** separately. From the folder you cloned into in step 2, run the following command to check Python, the image processing packages, and Blender.

```sh
python pipeline.py doctor
```

If the image processing packages are missing, run `python pipeline.py setup`, then repeat the check. See [Setup and execution](BUILD_GUIDE.md) for details.

Codex starts with the [project instructions](AGENTS.md). See the [specification](spec.md), [workflow](docs/README.md), [setup guide](BUILD_GUIDE.md), and [portability checks](validation/README.md).

## Human base meshes

Codex selects a base that fits the reference proportions and intended motion. **Male, female and child** share a quad layout and four expression keys for the eyelids and mouth. **Hero male and hero female** have fewer triangles and no built-in facial keys. To specify a starting point, say “Use the child base and match the face and limb proportions to my reference sheets.”

[![Wireframes of the male, female, child, hero male and hero female bases](bases/gallery.jpg)](bases/README.md)

[BLEND, GLB and joint close-ups](bases/README.md) · [Selection and fitting guide](docs/BASES.md) · [Motion tests and limitations](validation/bases.md)

The bases use [CC0 source assets](bases/README.md#sources) that are free to use, modify and redistribute. The repository includes the working files, so no extra download or add-on is needed. Retest expressions, joints and clothing after fitting. For subjects with different structures, such as animals and machines, Codex researches and records relevant references for that job.

## How the model is built

| Stage | Result |
|---|---|
| Research and planning | [Reference roles and scale checks](docs/QUALITY.md), source priorities for each part, and assembly methods |
| Camera registration | Views cropped from the originals, reference points, poses, visibility settings, and cameras locked in an empty scene |
| Shape candidates | Four options for the face or a difficult part, intermediate views and a recorded decision |
| Modeling | Custom parts, assembly code, and editable files for each stage |
| Measurement and visual review | Silhouettes, landmarks, widths, heights, distances, isolated and assembled close-ups, overlays, oblique views, and a turntable |
| Movement and clothing | Joint angles, volume between cross-sections, hidden fabric, attachments, and unwanted exposure in the Blender file and the GLB |
| Final visual audit | [Review without scores](docs/09-1-audit.md) before comparing observations with measurements. A solo recheck counts as partial verification. |
| Delivery | An editable BLEND file, a GLB for exchange, previews, comparisons, validation records, and reproduction instructions |

For humanoids, Codex builds the head, body, hair and ears, clothing, and final assembly in that order. For animals and objects, the stages follow the subject’s form and function. Garments continue behind obstructions unless the references show a genuine opening. See [clothing and layers](docs/06-layers.md) and [motion and volume checks](docs/09-motion.md).

Use `--input-kind illustration` for generated artwork. The workflow preserves silhouette, landmark and local differences for visual review. The artistic goal of roughly 95% likeness is qualitative. Use `--input-kind measured` for calibrated references. Measured views and earlier jobs retain the foreground Dice minimum of 0.95 and the primary front IoU minimum of 0.95. Both modes require visual review, functional checks and export verification.

### What gets checked separately?

- Codex checks the scale of each close-up against the full view, even on the same sheet. Joint markers, grids, and axes appear in the final model only when the design calls for them.
- Local measurements cover defining features such as eye spacing, cheek and jaw widths, lenses, controls, and mechanical joints. After assembly, Codex checks hidden surfaces and the overall appearance again.
- Checks cover grooves and gaps in bending skin or hoses, blocked ends on bands or sleeves, and intersections during motion. A failed local check puts approval on hold even when the overall score is high.

## Rig comparisons and optional cloth simulation

New rigged jobs measure local edge stretch, compression, area changes and unwanted movement on the opposite side in both the editable BLEND and the reimported GLB. The cross-section and volume checks still apply. After the initial visual review, open `checks/deformation/index.html` in the assembly revision to inspect the affected regions.

- [Compare two deliveries](docs/DEFORMATION.md) with `python pipeline.py strain NewJob --compare EarlierJob`. The command leaves both models intact.
- [Optional NeDO Cloth integration](docs/CLOTH.md) runs a proxy garment locally on CPU or WebGPU. Ordinary modeling and rig checks require no extra solver installation.
- [Validation results and limits](validation/deformation.md)

## Runtime and output location

The [setup guide](BUILD_GUIDE.md) lists the image processing packages and optional video tools. The project contains no separate application or built-in 3D generation model. The documents define the workflow. `pipeline.py` and its supporting modules prepare the job files, run measurements and assembly, and verify the results. Codex handles the actual modeling and visual decisions for each subject.

Use the same subject name for revisions. The last verified delivery stays visible while another job is in progress. Each job keeps its sources, reviews and approved files in `projects/<subject>/<job-id>/`. Preserve your edits under another name before refreshing the copies at the top. Back up both subject folders to resume work. Personal projects and deliveries stay out of Git. To copy just the workflow, follow the [copy instructions](BUILD_GUIDE.md).

The next [packaging policy](docs/10-delivery.md#다음-배포-방침) calls for an offline 3D viewer and review home in the distribution ZIP. This release links existing files. Automatic viewer and ZIP generation is deferred.
