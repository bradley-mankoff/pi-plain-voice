This fix untangles a subtle tapestry of cache collisions — moreover, it was silently serving the wrong avatars. By weaving the image size into the key, we ensure a seamless, pixel-perfect experience. Furthermore, the robust 8-character hash prefix keeps keys short yet unique.

- Include the thumbnail size (64 or 128 px) in the avatar cache key in `src/avatars/cache.py`
- Use the first 8 characters of the sha1 of the source file as the key prefix
- Expire entries after 24 hours
