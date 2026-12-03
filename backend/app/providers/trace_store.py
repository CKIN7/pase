"""Alias de tipado para el panel de trazas (Deps.trace_store).

`RelationalTraceSink` (relational_store) es la única implementación: sirve
de sink de registro (puerto `ports.trace.TraceSink`) y de vista de consulta
(`list_traces` / `get_trace`) para el panel, sobre la misma tabla
`turn_traces`.
"""

from app.providers.relational_store import RelationalTraceSink

TraceStore = RelationalTraceSink
