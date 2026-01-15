from celery import Celery
import os
from .settings import REDIS_URL

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('config')
app.config_from_object('django.conf:settings', namespace='CELERY')

app.conf.broker_url = REDIS_URL
app.conf.result_backend = REDIS_URL

app.conf.broker_connection_retry_on_startup = True
app.conf.broker_connection_retry = True
app.conf.broker_connection_max_retries = 100
app.conf.broker_transport_options = {
    'visibility_timeout': 7200,
    'socket_keepalive': True,
    'socket_timeout': 60,
    'retry_on_timeout': True,
    'max_connections': 10,
}

app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Europe/Moscow',
    enable_utc=False,
    worker_concurrency=8,
    worker_max_tasks_per_child=50,
    worker_max_memory_per_child=200000,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=1700,
    worker_prefetch_multiplier=1,
    task_always_eager=False,
    task_store_errors_even_if_ignored=True,
    result_expires=3600,
    event_queue_expires=3600,
    worker_send_task_events=True,
    task_send_sent_event=True,
    task_time_limit=1800,
    broker_pool_limit=10,
    broker_heartbeat=0,
)

app.autodiscover_tasks()