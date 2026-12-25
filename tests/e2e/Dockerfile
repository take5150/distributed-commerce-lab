FROM mcr.microsoft.com/playwright/python:v1.55.0-noble
RUN pip install playwright==1.55.0 pyee==13.0.1 greenlet==3.5.6 typing-extensions==4.16.0
COPY browser.py /browser.py
CMD ["python","/browser.py"]
