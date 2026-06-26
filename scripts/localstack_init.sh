#!/bin/bash
set -e

echo "[LocalStack] Creating S3 bucket: file-uploader-bucket"
awslocal s3 mb s3://file-uploader-bucket --region us-east-1
echo "[LocalStack] Bucket created successfully."
