import * as THREE from "three";

export interface ThermalUniforms {
  uThermalActive: { value: number };
  uTempBottom: { value: number };
  uTempTop: { value: number };
  uMinY: { value: number };
  uMaxY: { value: number };
}

export function createThermalMaterial(
  baseColor: string,
  roughness: number,
  metalness: number,
  extra?: THREE.MeshStandardMaterialParameters
): { material: THREE.MeshStandardMaterial; uniforms: ThermalUniforms } {
  const uniforms: ThermalUniforms = {
    uThermalActive: { value: 0 },
    uTempBottom: { value: 45 },
    uTempTop: { value: 65 },
    uMinY: { value: 0 },
    uMaxY: { value: 1.2 },
  };

  const material = new THREE.MeshStandardMaterial({
    color: baseColor,
    roughness,
    metalness,
    ...extra,
  });

  material.onBeforeCompile = (shader) => {
    shader.uniforms.uThermalActive = uniforms.uThermalActive;
    shader.uniforms.uTempBottom = uniforms.uTempBottom;
    shader.uniforms.uTempTop = uniforms.uTempTop;
    shader.uniforms.uMinY = uniforms.uMinY;
    shader.uniforms.uMaxY = uniforms.uMaxY;

    shader.vertexShader = shader.vertexShader
      .replace(
        "#include <common>",
        "#include <common>\nvarying float vThermalWorldY;"
      )
      .replace(
        "#include <worldpos_vertex>",
        "#include <worldpos_vertex>\nvThermalWorldY = (modelMatrix * vec4(transformed, 1.0)).y;"
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
        uniform float uThermalActive;
        uniform float uTempBottom;
        uniform float uTempTop;
        uniform float uMinY;
        uniform float uMaxY;
        varying float vThermalWorldY;
        vec3 twinguardThermalColor(float tempC) {
          float t = clamp((tempC - 25.0) / 105.0, 0.0, 1.0);
          vec3 c0 = vec3(0.11, 0.31, 0.85);
          vec3 c1 = vec3(0.05, 0.58, 0.53);
          vec3 c2 = vec3(0.92, 0.70, 0.03);
          vec3 c3 = vec3(0.86, 0.15, 0.15);
          if (t < 0.33) return mix(c0, c1, t / 0.33);
          if (t < 0.66) return mix(c1, c2, (t - 0.33) / 0.33);
          return mix(c2, c3, (t - 0.66) / 0.34);
        }`
      )
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
        if (uThermalActive > 0.5) {
          float frac = clamp((vThermalWorldY - uMinY) / max(0.001, uMaxY - uMinY), 0.0, 1.0);
          float temp = mix(uTempBottom, uTempTop, frac);
          diffuseColor.rgb = mix(diffuseColor.rgb, twinguardThermalColor(temp), 0.92);
        }`
      );
  };

  return { material, uniforms };
}
