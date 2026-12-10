// NEXT_PUBLIC_* values are inlined at build time, so they must be referenced literally.
const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL;

if (!apiBaseUrl) {
  throw new Error(
    "NEXT_PUBLIC_API_BASE_URL is not set. Copy frontend/.env.example to frontend/.env.local.",
  );
}

export const config = {
  apiBaseUrl: apiBaseUrl.replace(/\/+$/, ""),
} as const;
