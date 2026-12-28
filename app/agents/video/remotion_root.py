"""Remotion project entrypoint templates."""
def render_root_source() -> str:
    return """import React from "react";
import { Composition } from "remotion";
import { Video, videoConfig } from "./Video";

export const Root: React.FC = () => <Composition
  id={videoConfig.id}
  component={Video}
  durationInFrames={videoConfig.durationInFrames}
  fps={videoConfig.fps}
  width={videoConfig.width}
  height={videoConfig.height}
/>;
"""


def render_entry_source() -> str:
    return 'import { registerRoot } from "remotion";\nimport { Root } from "./Root";\n\nregisterRoot(Root);\n'


def render_package_manifest() -> str:
    return """{
  "private": true,
  "scripts": {
    "render": "remotion render index.ts oleg-video OlegVideo.mp4 --codec h264 --audio-codec aac"
  },
  "dependencies": {
    "@remotion/cli": "^4.0.0",
    "remotion": "^4.0.0",
    "react": "^18.0.0",
    "react-dom": "^18.0.0"
  },
  "devDependencies": {
    "typescript": "^5.0.0"
  }
}
"""
