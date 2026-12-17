---
name: cartridge-author
description: 根据获准材料制作或修订星光课程草案；不发布课程、不修改学员进度。
---
# 制卡 · 契约 v1

## Inputs
源材料及版本、课程目标、现有卡带版本、待处理的反馈编号和审校结论（若为修订）。

## Outputs
带来源定位的节点及先修关系、独立的目标和考核标准，或基于原版本的差异草案。缺证据就列为未解决，不编造。

## Composes With
复用 CartridgeFactory 的提取和建卡；将差异交给 evidence-review 和人工审核。课程的落库和发布由 Harness 处理。
