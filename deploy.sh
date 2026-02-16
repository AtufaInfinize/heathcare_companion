#!/usr/bin/env bash
#
# deploy.sh — Deploy the Wellbeing Companion to AWS ECS Fargate
#
# Prerequisites:
#   - AWS CLI v2 installed and configured (aws configure)
#   - Docker installed and running
#   - .env file in the project root with required environment variables
#
# Usage:
#   chmod +x deploy.sh
#   ./deploy.sh
#
set -euo pipefail

# ── Configuration ─────────────────────────────────────────────────────────
APP_NAME="wellbeing-companion"
AWS_REGION="us-east-1"
ECR_REPO="${APP_NAME}"
ECS_CLUSTER="${APP_NAME}-cluster"
ECS_SERVICE="${APP_NAME}-service"
ECS_TASK_FAMILY="${APP_NAME}-task"
CONTAINER_NAME="${APP_NAME}"
CONTAINER_PORT=8000
LOG_GROUP="/ecs/${APP_NAME}"
EXECUTION_ROLE_NAME="${APP_NAME}-ecs-execution-role"

TASK_CPU="1024"    # 1 vCPU
TASK_MEMORY="2048" # 2 GB

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.env"

echo "============================================"
echo "  Deploying ${APP_NAME} to ECS Fargate"
echo "============================================"
echo ""

# ── 1. Load environment variables from .env ───────────────────────────────
if [ ! -f "${ENV_FILE}" ]; then
    echo "ERROR: .env file not found at ${ENV_FILE}"
    echo "Copy .env.example to .env and fill in your credentials."
    exit 1
fi

echo "[1/8] Loading environment variables from .env ..."

# Source .env into shell variables (compatible with bash 3.x / macOS)
set -a
while IFS='=' read -r key value; do
    # Skip blank lines and comments
    case "$key" in ''|\#*) continue ;; esac
    key=$(echo "$key" | xargs)
    value=$(echo "$value" | xargs)
    [ -n "$key" ] && export "$key=$value"
done < "${ENV_FILE}"
set +a

# Verify required vars
for var in AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_REGION_NAME LLM_MODEL; do
    eval "val=\${$var:-}"
    if [ -z "$val" ]; then
        echo "ERROR: Required variable ${var} not found in .env"
        exit 1
    fi
done
echo "  -> Environment loaded"

# ── Get AWS Account ID ───────────────────────────────────────────────────
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text --region "${AWS_REGION}")
ECR_URI="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/${ECR_REPO}"
echo "  -> AWS Account: ${AWS_ACCOUNT_ID}"
echo ""

# ── 2. Create ECR Repository ─────────────────────────────────────────────
echo "[2/8] Setting up ECR repository ..."

if aws ecr describe-repositories --repository-names "${ECR_REPO}" --region "${AWS_REGION}" &>/dev/null; then
    echo "  -> ECR repository '${ECR_REPO}' already exists"
else
    aws ecr create-repository \
        --repository-name "${ECR_REPO}" \
        --region "${AWS_REGION}" \
        --image-scanning-configuration scanOnPush=true \
        --query 'repository.repositoryUri' \
        --output text
    echo "  -> ECR repository '${ECR_REPO}' created"
fi
echo ""

# ── 3. Build and Push Docker Image ───────────────────────────────────────
echo "[3/8] Building and pushing Docker image ..."

aws ecr get-login-password --region "${AWS_REGION}" | \
    docker login --username AWS --password-stdin "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

IMAGE_TAG="latest"
FULL_IMAGE="${ECR_URI}:${IMAGE_TAG}"

docker build -t "${APP_NAME}:${IMAGE_TAG}" "${SCRIPT_DIR}"
docker tag "${APP_NAME}:${IMAGE_TAG}" "${FULL_IMAGE}"
docker push "${FULL_IMAGE}"

echo "  -> Image pushed: ${FULL_IMAGE}"
echo ""

# ── 4. Create IAM Execution Role ─────────────────────────────────────────
echo "[4/8] Setting up IAM execution role ..."

if aws iam get-role --role-name "${EXECUTION_ROLE_NAME}" &>/dev/null; then
    EXECUTION_ROLE_ARN=$(aws iam get-role --role-name "${EXECUTION_ROLE_NAME}" --query 'Role.Arn' --output text)
    echo "  -> Execution role already exists: ${EXECUTION_ROLE_ARN}"
else
    TRUST_POLICY='{
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "ecs-tasks.amazonaws.com"},
            "Action": "sts:AssumeRole"
        }]
    }'

    EXECUTION_ROLE_ARN=$(aws iam create-role \
        --role-name "${EXECUTION_ROLE_NAME}" \
        --assume-role-policy-document "${TRUST_POLICY}" \
        --query 'Role.Arn' \
        --output text)

    aws iam attach-role-policy \
        --role-name "${EXECUTION_ROLE_NAME}" \
        --policy-arn "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"

    echo "  -> Execution role created: ${EXECUTION_ROLE_ARN}"
    echo "  -> Waiting for role propagation ..."
    sleep 10
fi
echo ""

# ── 5. Networking (Default VPC, Subnet, Security Group) ──────────────────
echo "[5/8] Setting up networking ..."

DEFAULT_VPC_ID=$(aws ec2 describe-vpcs \
    --filters "Name=is-default,Values=true" \
    --query 'Vpcs[0].VpcId' \
    --output text \
    --region "${AWS_REGION}")

if [ "${DEFAULT_VPC_ID}" = "None" ] || [ -z "${DEFAULT_VPC_ID}" ]; then
    echo "ERROR: No default VPC found in ${AWS_REGION}."
    echo "Create one with: aws ec2 create-default-vpc --region ${AWS_REGION}"
    exit 1
fi
echo "  -> Default VPC: ${DEFAULT_VPC_ID}"

SUBNET_ID=$(aws ec2 describe-subnets \
    --filters "Name=vpc-id,Values=${DEFAULT_VPC_ID}" "Name=default-for-az,Values=true" \
    --query 'Subnets[0].SubnetId' \
    --output text \
    --region "${AWS_REGION}")
echo "  -> Subnet: ${SUBNET_ID}"

SG_NAME="${APP_NAME}-sg"
SG_ID=$(aws ec2 describe-security-groups \
    --filters "Name=group-name,Values=${SG_NAME}" "Name=vpc-id,Values=${DEFAULT_VPC_ID}" \
    --query 'SecurityGroups[0].GroupId' \
    --output text \
    --region "${AWS_REGION}" 2>/dev/null || echo "None")

if [ "${SG_ID}" = "None" ] || [ -z "${SG_ID}" ]; then
    SG_ID=$(aws ec2 create-security-group \
        --group-name "${SG_NAME}" \
        --description "Allow inbound on port ${CONTAINER_PORT} for ${APP_NAME}" \
        --vpc-id "${DEFAULT_VPC_ID}" \
        --query 'GroupId' \
        --output text \
        --region "${AWS_REGION}")

    aws ec2 authorize-security-group-ingress \
        --group-id "${SG_ID}" \
        --protocol tcp \
        --port "${CONTAINER_PORT}" \
        --cidr 0.0.0.0/0 \
        --region "${AWS_REGION}"

    echo "  -> Security group created: ${SG_ID} (port ${CONTAINER_PORT} open)"
else
    echo "  -> Security group already exists: ${SG_ID}"
fi
echo ""

# ── 6. CloudWatch Log Group ──────────────────────────────────────────────
echo "[6/8] Setting up CloudWatch log group ..."

if aws logs describe-log-groups --log-group-name-prefix "${LOG_GROUP}" --region "${AWS_REGION}" \
    --query "logGroups[?logGroupName=='${LOG_GROUP}'].logGroupName" --output text | grep -q "${LOG_GROUP}"; then
    echo "  -> Log group already exists: ${LOG_GROUP}"
else
    aws logs create-log-group --log-group-name "${LOG_GROUP}" --region "${AWS_REGION}"
    aws logs put-retention-policy --log-group-name "${LOG_GROUP}" --retention-in-days 7 --region "${AWS_REGION}"
    echo "  -> Log group created: ${LOG_GROUP} (7-day retention)"
fi
echo ""

# ── 7. ECS Cluster + Task Definition ─────────────────────────────────────
echo "[7/8] Setting up ECS cluster and task definition ..."

if aws ecs describe-clusters --clusters "${ECS_CLUSTER}" --region "${AWS_REGION}" \
    --query "clusters[?status=='ACTIVE'].clusterName" --output text | grep -q "${ECS_CLUSTER}"; then
    echo "  -> ECS cluster already exists: ${ECS_CLUSTER}"
else
    aws ecs create-cluster --cluster-name "${ECS_CLUSTER}" --region "${AWS_REGION}" --output text > /dev/null
    echo "  -> ECS cluster created: ${ECS_CLUSTER}"
fi

# Build task definition JSON
TASK_DEF_FILE=$(mktemp /tmp/task-def-XXXXXX.json)

cat > "${TASK_DEF_FILE}" <<TASKEOF
{
    "family": "${ECS_TASK_FAMILY}",
    "networkMode": "awsvpc",
    "requiresCompatibilities": ["FARGATE"],
    "cpu": "${TASK_CPU}",
    "memory": "${TASK_MEMORY}",
    "executionRoleArn": "${EXECUTION_ROLE_ARN}",
    "containerDefinitions": [
        {
            "name": "${CONTAINER_NAME}",
            "image": "${FULL_IMAGE}",
            "portMappings": [
                {
                    "containerPort": ${CONTAINER_PORT},
                    "protocol": "tcp"
                }
            ],
            "environment": [
                {"name": "AWS_REGION_NAME", "value": "${AWS_REGION_NAME:-us-east-1}"},
                {"name": "AWS_DEFAULT_REGION", "value": "${AWS_REGION_NAME:-us-east-1}"},
                {"name": "AWS_ACCESS_KEY_ID", "value": "${AWS_ACCESS_KEY_ID}"},
                {"name": "AWS_SECRET_ACCESS_KEY", "value": "${AWS_SECRET_ACCESS_KEY}"},
                {"name": "LLM_MODEL", "value": "${LLM_MODEL}"},
                {"name": "LLM_TEMPERATURE", "value": "${LLM_TEMPERATURE:-0.7}"},
                {"name": "NOVA_SONIC_MODEL_ID", "value": "${NOVA_SONIC_MODEL_ID:-amazon.nova-2-sonic-v1:0}"},
                {"name": "NOVA_SONIC_VOICE_ID", "value": "${NOVA_SONIC_VOICE_ID:-tiffany}"},
                {"name": "WELLBEING_CONTENT_PATH", "value": "${WELLBEING_CONTENT_PATH:-data/wellbeing_content.json}"},
                {"name": "DATABASE_URL", "value": "${DATABASE_URL:-sqlite:///wellbeing.db}"},
                {"name": "MEM0_API_KEY", "value": "${MEM0_API_KEY:-}"}
            ],
            "logConfiguration": {
                "logDriver": "awslogs",
                "options": {
                    "awslogs-group": "${LOG_GROUP}",
                    "awslogs-region": "${AWS_REGION}",
                    "awslogs-stream-prefix": "ecs"
                }
            },
            "healthCheck": {
                "command": ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:8000/health')\" || exit 1"],
                "interval": 30,
                "timeout": 5,
                "retries": 3,
                "startPeriod": 15
            },
            "essential": true
        }
    ]
}
TASKEOF

TASK_DEF_ARN=$(aws ecs register-task-definition \
    --cli-input-json "file://${TASK_DEF_FILE}" \
    --region "${AWS_REGION}" \
    --query 'taskDefinition.taskDefinitionArn' \
    --output text)

rm -f "${TASK_DEF_FILE}"
echo "  -> Task definition registered: ${TASK_DEF_ARN}"
echo ""

# ── 8. Create or Update ECS Service ──────────────────────────────────────
echo "[8/8] Creating/updating ECS service ..."

SERVICE_EXISTS=$(aws ecs describe-services \
    --cluster "${ECS_CLUSTER}" \
    --services "${ECS_SERVICE}" \
    --region "${AWS_REGION}" \
    --query "services[?status=='ACTIVE'].serviceName" \
    --output text 2>/dev/null || echo "")

if [ -n "${SERVICE_EXISTS}" ] && [ "${SERVICE_EXISTS}" != "None" ]; then
    aws ecs update-service \
        --cluster "${ECS_CLUSTER}" \
        --service "${ECS_SERVICE}" \
        --task-definition "${TASK_DEF_ARN}" \
        --force-new-deployment \
        --region "${AWS_REGION}" \
        --output text > /dev/null
    echo "  -> Service updated with new task definition"
else
    aws ecs create-service \
        --cluster "${ECS_CLUSTER}" \
        --service-name "${ECS_SERVICE}" \
        --task-definition "${TASK_DEF_ARN}" \
        --desired-count 1 \
        --launch-type FARGATE \
        --network-configuration "awsvpcConfiguration={subnets=[${SUBNET_ID}],securityGroups=[${SG_ID}],assignPublicIp=ENABLED}" \
        --region "${AWS_REGION}" \
        --output text > /dev/null
    echo "  -> Service created: ${ECS_SERVICE}"
fi
echo ""

# ── Wait for task and get public IP ───────────────────────────────────────
echo "Waiting for task to start (this may take 1-3 minutes) ..."

for i in $(seq 1 30); do
    TASK_ARN=$(aws ecs list-tasks \
        --cluster "${ECS_CLUSTER}" \
        --service-name "${ECS_SERVICE}" \
        --desired-status RUNNING \
        --region "${AWS_REGION}" \
        --query 'taskArns[0]' \
        --output text 2>/dev/null || echo "None")

    if [ "${TASK_ARN}" != "None" ] && [ -n "${TASK_ARN}" ]; then
        ENI_ID=$(aws ecs describe-tasks \
            --cluster "${ECS_CLUSTER}" \
            --tasks "${TASK_ARN}" \
            --region "${AWS_REGION}" \
            --query "tasks[0].attachments[0].details[?name=='networkInterfaceId'].value" \
            --output text)

        if [ -n "${ENI_ID}" ] && [ "${ENI_ID}" != "None" ]; then
            PUBLIC_IP=$(aws ec2 describe-network-interfaces \
                --network-interface-ids "${ENI_ID}" \
                --region "${AWS_REGION}" \
                --query 'NetworkInterfaces[0].Association.PublicIp' \
                --output text 2>/dev/null || echo "None")

            if [ "${PUBLIC_IP}" != "None" ] && [ -n "${PUBLIC_IP}" ]; then
                echo ""
                echo "============================================"
                echo "  DEPLOYMENT SUCCESSFUL!"
                echo "============================================"
                echo ""
                echo "  App URL:       http://${PUBLIC_IP}:${CONTAINER_PORT}"
                echo "  Health check:  http://${PUBLIC_IP}:${CONTAINER_PORT}/health"
                echo "  API docs:      http://${PUBLIC_IP}:${CONTAINER_PORT}/docs"
                echo "  WebSocket:     ws://${PUBLIC_IP}:${CONTAINER_PORT}/voice"
                echo ""
                echo "  ECS Cluster:   ${ECS_CLUSTER}"
                echo "  ECS Service:   ${ECS_SERVICE}"
                echo "  Task ARN:      ${TASK_ARN}"
                echo ""
                echo "  View logs:"
                echo "    aws logs tail ${LOG_GROUP} --follow --region ${AWS_REGION}"
                echo ""
                echo "  Teardown:"
                echo "    aws ecs update-service --cluster ${ECS_CLUSTER} --service ${ECS_SERVICE} --desired-count 0 --region ${AWS_REGION}"
                echo "    aws ecs delete-service --cluster ${ECS_CLUSTER} --service ${ECS_SERVICE} --force --region ${AWS_REGION}"
                echo "    aws ecs delete-cluster --cluster ${ECS_CLUSTER} --region ${AWS_REGION}"
                echo "    aws ecr delete-repository --repository-name ${ECR_REPO} --force --region ${AWS_REGION}"
                echo "    aws ec2 delete-security-group --group-id ${SG_ID} --region ${AWS_REGION}"
                echo "    aws iam detach-role-policy --role-name ${EXECUTION_ROLE_NAME} --policy-arn arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
                echo "    aws iam delete-role --role-name ${EXECUTION_ROLE_NAME}"
                echo "    aws logs delete-log-group --log-group-name ${LOG_GROUP} --region ${AWS_REGION}"
                echo ""
                exit 0
            fi
        fi
    fi

    echo "  ... waiting (attempt ${i}/30)"
    sleep 10
done

echo ""
echo "WARNING: Task did not reach RUNNING state within 5 minutes."
echo "Check the ECS console or run:"
echo "  aws ecs describe-services --cluster ${ECS_CLUSTER} --services ${ECS_SERVICE} --region ${AWS_REGION}"
echo "  aws logs tail ${LOG_GROUP} --region ${AWS_REGION}"
exit 1
