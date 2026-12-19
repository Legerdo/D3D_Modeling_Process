# D3D Modeling Process

[한국어](README.md) · **English**

**D3D Modeling Process lets you give Codex two reference images and have it build a 3D model in Blender.** Codex creates individual parts, assembles them, and renders the model from the same angles as the references. It also checks surfaces hidden by clothing, tests joint movement, and records the results.

## What you need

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

### Check the project environment

Install **Python 3.11 or later** separately. From the project root, run the following command to check Python, the image processing packages, and Blender.

```sh
python pipeline.py doctor
```

If the image processing packages are missing, run `python pipeline.py setup`, then repeat the check. See [Setup and execution](BUILD_GUIDE.md) for details.

## Prepare two reference images

Choose the English or Korean prompt from the [reference image prompt guide](refrence_picture_source_prompt_guild.md). Replace the text in brackets with your character’s genre, source work, and name.

1. **Color model sheet** — Show the fully dressed character and a separate hairless head from the front, right side, back, and top.
2. **Gray articulated mannequin sheet** — Show the body in the same pose and proportions from those four angles. Make the joint positions and the forms hidden by clothing visible.

Check that the overall height and the levels of the shoulders, pelvis, and knees match across both images. Attach both to your Codex request.

## Getting started

1. Copy this entire folder to the location of your choice and **open the copied folder itself** in Codex. The original project, old conversations, extra skills, and previously completed models are unnecessary.
2. Attach the photos or drawings and tell Codex what to model and how you plan to use it. For example, you could write the following.

   > Build a new model from these two sheets. Use the color sheet for the head and clothing, and the mannequin sheet for the body. Keep the clothes and accessories separately editable and rig the joints for movement. After assembly, compare each view with the original artwork.

3. When you supply several images, identify which parts each image should guide. You don’t need to prepare forms, coordinates, or Python code. You can also start with one image. Codex will identify any views it couldn’t verify.

Codex starts with the [project instructions](AGENTS.md). See the [specification](spec.md), [workflow](docs/README.md), [setup guide](BUILD_GUIDE.md), and [portability checks](validation/README.md).

## How the model is built

| Stage | Result |
|---|---|
| Research and planning | [Reference roles and scale checks](docs/QUALITY.md), source priorities for each part, and assembly methods |
| Camera registration | Views cropped from the originals, reference points, poses, visibility settings, and cameras locked in an empty scene |
| Modeling | Custom parts, assembly code, and editable files for each stage |
| Measurement and visual review | Silhouettes, landmarks, widths, heights, distances, isolated and assembled close-ups, overlays, oblique views, and a turntable |
| Movement and clothing | Joint angles, volume between cross-sections, hidden fabric, attachments, and unwanted exposure in the Blender file and the GLB |
| Final visual audit | [Review without scores](docs/09-1-audit.md) before comparing observations with measurements. A solo recheck counts as partial verification. |
| Delivery | An editable BLEND file, a GLB for exchange, previews, comparisons, validation records, and reproduction instructions |

For humanoids, Codex builds the head, body, hair and ears, clothing, and final assembly in that order. For animals and objects, the stages follow the subject’s form and function. Garments continue behind obstructions unless the references show a genuine opening. See [clothing and layers](docs/06-layers.md) and [motion and volume checks](docs/09-motion.md).

Approval requires a foreground IoU of at least 95% for the primary front view and a Dice score of at least 95% for each reference view. **These percentages measure silhouette overlap in a given view.** Codex separately checks eye, chin, and joint positions, color errors, occlusion, volume loss, and gaps. The production notes record conflicting references and any areas that remain unverified.

### What gets checked separately?

- Codex checks the scale of each close-up against the full view, even on the same sheet. Joint markers, grids, and axes appear in the final model only when the design calls for them.
- Local measurements cover defining features such as eye spacing, cheek and jaw widths, lenses, controls, and mechanical joints. After assembly, Codex checks hidden surfaces and the overall appearance again.
- Checks cover grooves and gaps in bending skin or hoses, blocked ends on bands or sleeves, and intersections during motion. A failed local check puts approval on hold even when the overall score is high.

## Runtime and output location

The [setup guide](BUILD_GUIDE.md) lists the image processing packages and optional video tools. The project contains no separate application or built-in 3D generation model. The documents define the workflow. `pipeline.py` and its supporting modules prepare the job files, run measurements and assembly, and verify the results. Codex handles the actual modeling and visual decisions for each subject.

Each job is stored in `models/<subject>_<YYYYMMDD>_Blender/`. Keep the entire job folder to resume work. To copy just the workflow, follow the [copy instructions](BUILD_GUIDE.md).
