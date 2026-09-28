import argparse

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m pa_sakha_api")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    # Seconds to finish in-flight requests after SIGTERM; DBOS then stops with the lifespan and
    # resumes unfinished workflows on the next start. Keep it under the platform's stop timeout.
    parser.add_argument("--graceful-timeout", type=int, default=20)
    args = parser.parse_args()
    uvicorn.run(
        "pa_sakha_api.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        timeout_graceful_shutdown=args.graceful_timeout,
        proxy_headers=True,
        forwarded_allow_ips="*",  # behind the load balancer or the web proxy only
    )


if __name__ == "__main__":
    main()
