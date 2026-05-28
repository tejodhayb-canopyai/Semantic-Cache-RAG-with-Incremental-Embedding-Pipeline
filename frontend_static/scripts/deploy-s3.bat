@echo off
REM ============================================================================
REM SALES COACH FRONTEND - S3 STATIC DEPLOYMENT
REM ============================================================================
REM This script creates an S3 bucket and deploys the static frontend
REM ============================================================================

setlocal enabledelayedexpansion

REM Configuration
set BUCKET_NAME=sales-coach-frontend-static
set REGION=us-east-1

echo ============================================================================
echo SALES COACH FRONTEND - S3 STATIC DEPLOYMENT
echo ============================================================================
echo Bucket: %BUCKET_NAME%
echo Region: %REGION%
echo ============================================================================

REM Step 1: Create S3 bucket
echo.
echo [Step 1/5] Creating S3 bucket...
aws s3api create-bucket --bucket %BUCKET_NAME% --region %REGION% 2>nul
if %errorlevel% neq 0 (
    echo Bucket may already exist, continuing...
)

REM Step 2: Disable block public access
echo.
echo [Step 2/5] Configuring public access...
aws s3api put-public-access-block --bucket %BUCKET_NAME% --public-access-block-configuration "BlockPublicAcls=false,IgnorePublicAcls=false,BlockPublicPolicy=false,RestrictPublicBuckets=false"

REM Step 3: Enable static website hosting
echo.
echo [Step 3/5] Enabling static website hosting...
aws s3 website s3://%BUCKET_NAME%/ --index-document index.html --error-document index.html

REM Step 4: Set bucket policy for public read
echo.
echo [Step 4/5] Setting bucket policy...
echo {> bucket-policy.json
echo   "Version": "2012-10-17",>> bucket-policy.json
echo   "Statement": [>> bucket-policy.json
echo     {>> bucket-policy.json
echo       "Sid": "PublicReadGetObject",>> bucket-policy.json
echo       "Effect": "Allow",>> bucket-policy.json
echo       "Principal": "*",>> bucket-policy.json
echo       "Action": "s3:GetObject",>> bucket-policy.json
echo       "Resource": "arn:aws:s3:::%BUCKET_NAME%/*">> bucket-policy.json
echo     }>> bucket-policy.json
echo   ]>> bucket-policy.json
echo }>> bucket-policy.json

aws s3api put-bucket-policy --bucket %BUCKET_NAME% --policy file://bucket-policy.json
del bucket-policy.json

REM Step 5: Upload files
echo.
echo [Step 5/5] Uploading static files...
aws s3 sync ..\out\ s3://%BUCKET_NAME%/ --delete

echo.
echo ============================================================================
echo DEPLOYMENT COMPLETE!
echo ============================================================================
echo.
echo Your website is available at:
echo   http://%BUCKET_NAME%.s3-website-%REGION%.amazonaws.com
echo.
echo IMPORTANT: For HTTPS and custom domain, set up CloudFront.
echo Run: scripts\setup-cloudfront.bat
echo ============================================================================

endlocal

