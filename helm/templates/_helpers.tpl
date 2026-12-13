{{/*
Expand the name of the chart.
*/}}
{{- define "kure.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
We truncate at 63 chars because some Kubernetes name fields are limited to this (by the DNS naming spec).
If release name contains chart name it will be used as a full name.
*/}}
{{- define "kure.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "kure.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "kure.labels" -}}
helm.sh/chart: {{ include "kure.chart" . }}
{{ include "kure.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/*
Selector labels
*/}}
{{- define "kure.selectorLabels" -}}
app.kubernetes.io/name: {{ include "kure.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Render an env var entry that accepts either a plain scalar or a map containing valueFrom (secretKeyRef / configMapKeyRef).
Usage: {{ include "kure.envItem" (dict "name" "MY_VAR" "val" .Values.myField) | nindent 8 }}
*/}}
{{- define "kure.envItem" -}}
- name: {{ .name }}
{{- if kindIs "map" .val }}
{{- toYaml .val | nindent 2 }}
{{- else }}
  value: {{ .val | quote }}
{{- end }}
{{- end }}