# Gunicorn production configuration for DINAMO Pro
import multiprocessing
import os

# Server socket
bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"

# Workers
workers = min(2, multiprocessing.cpu_count())
threads = 4
worker_class = "gthread"
worker_connections = 100
timeout = 120
keepalive = 5
max_requests = 500
max_requests_jitter = 50

# Logging
accesslog = "-"
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info")
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(D)sµs'

# Process naming
proc_name = "dinamo_pro"

# Security
limit_request_line = 4096
limit_request_fields = 50
