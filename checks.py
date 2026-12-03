"""Assertions run against the mocked AWS account after `terraform apply` (see local-test.sh)."""
import json
import os

import boto3

EP = os.environ.get("AWS_ENDPOINT_URL")  # unset = real AWS
OUT = {k: v["value"] for k, v in json.load(open(os.environ["TF_OUTPUTS"])).items()}
ec2 = boto3.client("ec2", endpoint_url=EP)
s3 = boto3.client("s3", endpoint_url=EP)
iam = boto3.client("iam", endpoint_url=EP)
PASSED = []


def check(name, cond, detail=""):
    if not cond:
        raise SystemExit(f"FAIL: {name} {detail}")
    PASSED.append(name)
    print(f"PASS: {name}" + (f" ({detail})" if detail else ""))

lam = boto3.client("lambda", endpoint_url=EP)
fn = lam.get_function(FunctionName=OUT["function_name"])["Configuration"]
check("Lambda deployed with nodejs20.x runtime", fn["Runtime"] == "nodejs20.x" and fn["Handler"] == "index.handler")
pol = iam.get_role_policy(RoleName=OUT["role_name"], PolicyName="UserDataGetItemOnly")["PolicyDocument"]["Statement"][0]
check("inline policy: only dynamodb:GetItem on the UserData table", pol["Action"] == ["dynamodb:GetItem"] and pol["Resource"] == OUT["table_arn"])
import subprocess
r = subprocess.run(["node", "lambda/test.mjs"], capture_output=True, text=True, env={**os.environ, **({"AWS_ENDPOINT_URL": EP} if EP else {})})
print(r.stdout.strip()); print(r.stderr.strip()[-500:])
check("Node.js handler tests pass against the mocked DynamoDB", r.returncode == 0)

apigw = boto3.client("apigateway", endpoint_url=EP)
res = {r["path"]: r for r in apigw.get_resources(restApiId=OUT["api_id"])["items"]}
check("API has /users resource with GET", "/users" in res and "GET" in res["/users"].get("resourceMethods", {}))
integ = apigw.get_integration(restApiId=OUT["api_id"], resourceId=res["/users"]["id"], httpMethod="GET")
check("GET /users uses Lambda proxy integration", integ["type"] == "AWS_PROXY" and OUT["function_name"] in integ["uri"])
check("deployed to the prod stage", apigw.get_stage(restApiId=OUT["api_id"], stageName="prod")["stageName"] == "prod")

import json as _j, time, urllib.request
spec = _j.load(open("openapi.json"))
check("OpenAPI doc describes GET /users with 200/400/404", set(spec["paths"]["/users"]["get"]["responses"]) >= {"200", "400", "404"})
p = subprocess.Popen(["node", "local-api.mjs"], env={**os.environ, **({"AWS_ENDPOINT_URL": EP} if EP else {}), "PORT": "3917"}, stdout=subprocess.PIPE)
try:
    for _ in range(50):
        try:
            body = urllib.request.urlopen("http://localhost:3917/users?userId=1").read().decode(); break
        except Exception:
            time.sleep(0.2)
    check("curl through the local API -> Lambda -> DynamoDB", _j.loads(body)["email"] == "test@example.com", body)
finally:
    p.terminate()

print(f"ALL {len(PASSED)} CHECKS PASSED")
