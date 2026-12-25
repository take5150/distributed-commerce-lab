import os
from opentelemetry import propagate, trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.instrumentation.grpc import GrpcInstrumentorClient, GrpcInstrumentorServer


def setup():
    if os.getenv("TRACE_ENABLED") != "1":
        return
    provider = TracerProvider(resource=Resource.create({"service.name": os.environ["SERVICE"]}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(insecure=True)))
    trace.set_tracer_provider(provider)
    for cls in (RequestsInstrumentor, GrpcInstrumentorClient, GrpcInstrumentorServer):
        cls().instrument()


def carrier():
    data: dict[str, str] = {}
    propagate.inject(data)
    return data


def span(name, headers):
    return trace.get_tracer("commerce").start_as_current_span(
        name, context=propagate.extract(headers)
    )
