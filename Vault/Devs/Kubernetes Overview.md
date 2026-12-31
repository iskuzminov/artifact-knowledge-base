---
id: 01MB4D0SWS8GH5VPV26EQCFHTY
type: dev
created: 2026-12-30 21:17:10
updated: 2026-12-30 21:17:10
url: https://kubernetes.io/docs/concepts/overview/
tags:
  - containers/kubernetes
---

# Kubernetes Overview

Обзор Kubernetes — платформы оркестрации контейнеров: архитектура кластера, объекты API и принципы декларативного управления.

## Контекст

Монолитные и контейнеризированные приложения трудно масштабировать и обновлять вручную; Kubernetes автоматизирует развёртывание, масштабирование и самовосстановление.

## Принципы работы

- Декларативная модель: описываете желаемое состояние, control plane приводит к нему кластер\n- Control plane (API server, etcd, scheduler, controller-manager) и рабочие узлы с kubelet\n- Поды — минимальная единица развёртывания, абстракции выше: Deployment, Service, Ingress

## Реализация

`kubectl apply -f deployment.yaml` создаёт Deployment, который управляет ReplicaSet и подами; Service даёт стабильный виртуальный IP для доступа к подам.

## Примеры

Deployment с 3 репликами nginx; Service типа ClusterIP; горизонтальное масштабирование через `kubectl scale`.

## Ограничения

Сложность эксплуатации control plane, требования к сети и хранилищу; для малых проектов избыточен.