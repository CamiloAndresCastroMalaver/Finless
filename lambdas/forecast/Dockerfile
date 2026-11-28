FROM public.ecr.aws/lambda/python:3.12

ENV HF_HOME=/opt/hf \
    PIP_NO_CACHE_DIR=1 \
    OMP_NUM_THREADS=2

RUN dnf install -y git && dnf clean all

RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install numpy huggingface_hub "timesfm[torch] @ git+https://github.com/google-research/timesfm.git"

RUN python -c "import timesfm; timesfm.TimesFM_2p5_200M_torch.from_pretrained('google/timesfm-2.5-200m-pytorch')"

ENV HF_HUB_OFFLINE=1

COPY app.py ${LAMBDA_TASK_ROOT}/

CMD ["app.handler"]