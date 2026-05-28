@echo off
REM ============================================================================
REM SALES COACH FRONTEND - CLOUDFRONT SETUP
REM ============================================================================
REM This script creates a CloudFront distribution for HTTPS access
REM ============================================================================

setlocal enabledelayedexpansion

REM Configuration
set BUCKET_NAME=sales-coach-frontend-static
set REGION=us-east-1

echo ============================================================================
echo SALES COACH FRONTEND - CLOUDFRONT SETUP
echo ============================================================================

REM Create CloudFront distribution config
echo.
echo [Step 1/2] Creating CloudFront distribution configuration...

echo {> cloudfront-config.json
echo   "CallerReference": "sales-coach-%date:~-4%%date:~4,2%%date:~7,2%-%time:~0,2%%time:~3,2%",>> cloudfront-config.json
echo   "Comment": "Sales Coach Static Frontend",>> cloudfront-config.json
echo   "Enabled": true,>> cloudfront-config.json
echo   "Origins": {>> cloudfront-config.json
echo     "Quantity": 1,>> cloudfront-config.json
echo     "Items": [>> cloudfront-config.json
echo       {>> cloudfront-config.json
echo         "Id": "S3-sales-coach-frontend",>> cloudfront-config.json
echo         "DomainName": "%BUCKET_NAME%.s3-website-%REGION%.amazonaws.com",>> cloudfront-config.json
echo         "CustomOriginConfig": {>> cloudfront-config.json
echo           "HTTPPort": 80,>> cloudfront-config.json
echo           "HTTPSPort": 443,>> cloudfront-config.json
echo           "OriginProtocolPolicy": "http-only">> cloudfront-config.json
echo         }>> cloudfront-config.json
echo       }>> cloudfront-config.json
echo     ]>> cloudfront-config.json
echo   },>> cloudfront-config.json
echo   "DefaultCacheBehavior": {>> cloudfront-config.json
echo     "TargetOriginId": "S3-sales-coach-frontend",>> cloudfront-config.json
echo     "ViewerProtocolPolicy": "redirect-to-https",>> cloudfront-config.json
echo     "AllowedMethods": ["GET", "HEAD"],>> cloudfront-config.json
echo     "CachedMethods": ["GET", "HEAD"],>> cloudfront-config.json
echo     "ForwardedValues": {>> cloudfront-config.json
echo       "QueryString": true,>> cloudfront-config.json
echo       "Cookies": { "Forward": "none" }>> cloudfront-config.json
echo     },>> cloudfront-config.json
echo     "MinTTL": 0,>> cloudfront-config.json
echo     "DefaultTTL": 86400,>> cloudfront-config.json
echo     "MaxTTL": 31536000,>> cloudfront-config.json
echo     "Compress": true>> cloudfront-config.json
echo   },>> cloudfront-config.json
echo   "CustomErrorResponses": {>> cloudfront-config.json
echo     "Quantity": 1,>> cloudfront-config.json
echo     "Items": [>> cloudfront-config.json
echo       {>> cloudfront-config.json
echo         "ErrorCode": 404,>> cloudfront-config.json
echo         "ResponsePagePath": "/index.html",>> cloudfront-config.json
echo         "ResponseCode": "200",>> cloudfront-config.json
echo         "ErrorCachingMinTTL": 300>> cloudfront-config.json
echo       }>> cloudfront-config.json
echo     ]>> cloudfront-config.json
echo   },>> cloudfront-config.json
echo   "DefaultRootObject": "index.html",>> cloudfront-config.json
echo   "PriceClass": "PriceClass_100">> cloudfront-config.json
echo }>> cloudfront-config.json

echo.
echo [Step 2/2] Creating CloudFront distribution...
echo This may take a few minutes...

aws cloudfront create-distribution --distribution-config file://cloudfront-config.json > cloudfront-output.json

if %errorlevel% neq 0 (
    echo ERROR: Failed to create CloudFront distribution
    del cloudfront-config.json
    exit /b 1
)

echo.
echo ============================================================================
echo CLOUDFRONT DISTRIBUTION CREATED!
echo ============================================================================
echo.
echo Check cloudfront-output.json for the distribution details.
echo The CloudFront domain will be something like: d1234567890.cloudfront.net
echo.
echo NEXT STEPS:
echo 1. Wait for CloudFront distribution to deploy (Status: Deployed)
echo 2. Update Okta redirect URI to: https://YOUR-CLOUDFRONT-DOMAIN/callback/
echo 3. Update frontend .env with the new URL
echo ============================================================================

del cloudfront-config.json

endlocal

