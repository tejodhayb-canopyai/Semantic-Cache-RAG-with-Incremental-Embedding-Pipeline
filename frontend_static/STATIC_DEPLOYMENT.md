# S3 Static Deployment Guide

This frontend has been configured for static export to AWS S3.

## Overview

The application uses:
- **Next.js Static Export** (`output: "export"`) for S3 hosting
- **Client-side Okta PKCE** for authentication (replaces NextAuth)
- **CloudFront** for HTTPS and SPA routing

## Quick Start

### 1. Configure Environment Variables

Copy the example environment file:
```bash
cp .env.static.example .env.local
```

Edit `.env.local` with your values:
```env
NEXT_PUBLIC_API_URL=https://your-api.execute-api.region.amazonaws.com
NEXT_PUBLIC_OKTA_ISSUER=https://your-domain.okta.com
NEXT_PUBLIC_OKTA_CLIENT_ID=your-spa-client-id
NEXT_PUBLIC_OKTA_REDIRECT_URI=https://your-cloudfront-domain.com/callback/
```

### 2. Build the Static Site

```bash
npm run build
```

This generates the `out/` directory with all static files.

### 3. Test Locally

```bash
npm run serve:static
```

Open http://localhost:3000 to test.

### 4. Deploy to S3

Upload the `out/` directory contents to your S3 bucket:
```bash
aws s3 sync out/ s3://your-bucket-name --delete
```

## AWS Infrastructure Setup

### S3 Bucket

1. Create an S3 bucket (e.g., `sales-coach-frontend-prod`)
2. **Block all public access** (we'll use CloudFront)
3. Enable static website hosting:
   - Index document: `index.html`
   - Error document: `index.html` (for SPA routing)

### CloudFront Distribution

1. Create a CloudFront distribution
2. Origin settings:
   - Origin domain: Your S3 bucket
   - Origin access: **Origin Access Control (OAC)** recommended
3. Default cache behavior:
   - Viewer protocol policy: Redirect HTTP to HTTPS
   - Cache policy: CachingOptimized
4. **Custom error responses** (critical for SPA routing):
   - 403 → `/index.html` with HTTP 200
   - 404 → `/index.html` with HTTP 200
5. SSL certificate: Request in ACM (us-east-1)

### S3 Bucket Policy (for OAC)

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "AllowCloudFrontServicePrincipal",
            "Effect": "Allow",
            "Principal": {
                "Service": "cloudfront.amazonaws.com"
            },
            "Action": "s3:GetObject",
            "Resource": "arn:aws:s3:::your-bucket-name/*",
            "Condition": {
                "StringEquals": {
                    "AWS:SourceArn": "arn:aws:cloudfront::YOUR_ACCOUNT_ID:distribution/YOUR_DISTRIBUTION_ID"
                }
            }
        }
    ]
}
```

## Okta Configuration

### Create SPA Application

1. In Okta Admin Console, go to Applications → Create App Integration
2. Select **OIDC - OpenID Connect**
3. Select **Single-Page Application**
4. Configure:
   - App name: Sales Coach Frontend (Static)
   - Grant type: Authorization Code (PKCE is automatic for SPA)
   - Sign-in redirect URIs: `https://your-domain.com/callback/`
   - Sign-out redirect URIs: `https://your-domain.com/`
   - Controlled access: As needed

### Trusted Origins

Add your domain to Security → API → Trusted Origins:
- Origin URL: `https://your-domain.com`
- Type: CORS and Redirect

## File Structure Changes

These files were added/modified for static export:

### New Files
- `lib/okta.ts` - Client-side Okta PKCE authentication
- `components/auth-provider-static.tsx` - Static auth provider
- `components/providers-static.tsx` - Static providers wrapper
- `app/(auth)/callback/page.tsx` - OAuth callback handler
- `.env.static.example` - Environment template
- `STATIC_DEPLOYMENT.md` - This file

### Modified Files
- `next.config.ts` - Changed to `output: "export"`
- `components/providers.tsx` - Uses static auth provider
- `app/(auth)/login/page.tsx` - Uses static auth
- `app/(auth)/register/page.tsx` - Uses static auth
- `app/(chat)/layout.tsx` - Uses static auth
- `components/app-sidebar.tsx` - Uses static auth
- `components/sidebar-user-nav.tsx` - Uses static auth
- `package.json` - Added static build scripts

### Disabled Files
- `middleware.ts.bak` - Middleware (not supported in static export)

## Reverting to Server-Side Deployment

To revert to NextAuth/standalone mode:

1. In `next.config.ts`:
   - Change `output: "export"` to `output: "standalone"`
   - Remove `trailingSlash: true`
   - Remove `unoptimized: true` from images

2. In `components/providers.tsx`:
   - Uncomment the NextAuth version
   - Comment out the static version

3. Update all files importing `auth-provider-static` to use `auth-provider`:
   - `app/(auth)/login/page.tsx`
   - `app/(auth)/register/page.tsx`
   - `app/(chat)/layout.tsx`
   - `components/app-sidebar.tsx`
   - `components/sidebar-user-nav.tsx`

4. Rename middleware back:
   ```bash
   mv middleware.ts.bak middleware.ts
   ```

5. Restore Okta environment variables:
   - `OKTA_CLIENT_ID`
   - `OKTA_CLIENT_SECRET`
   - `OKTA_ISSUER`
   - `NEXTAUTH_SECRET`
   - `NEXTAUTH_URL`

## Troubleshooting

### 404 on page refresh
- Ensure CloudFront custom error responses are configured
- Check that S3 error document is set to `index.html`

### Okta login fails
- Verify redirect URI matches exactly (including trailing slash)
- Check that domain is in Trusted Origins
- Ensure app is configured as SPA (not Web Application)

### CORS errors
- Add your domain to Okta Trusted Origins
- Verify backend CORS allows your CloudFront domain

### Build fails
- Run `npm run lint` to check for errors
- Ensure all environment variables are set

