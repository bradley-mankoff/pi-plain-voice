In today's fast-paced delivery landscape, reliability is crucial. This change leverages exponential backoff — a robust, battle-tested strategy — to make our webhook retries seamless. Moreover, it gracefully handles transient failures, ensuring no event falls through the cracks. It's important to note that this is a game-changer for our notification pipeline.

- Retry failed webhook deliveries up to 3 times with a 2s base delay and a 30s cap
- Only retry on 429 and 5xx responses from `src/webhooks/sender.py`
- Log each attempt with event id in `deliveries.log`
