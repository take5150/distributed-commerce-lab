#!/bin/bash
set -eu
python - <<'PY'
import boto3,os,json
def client(name):
    return boto3.client(name,region_name="us-east-1",endpoint_url="http://localhost:4566",aws_access_key_id="test",aws_secret_access_key="test")
if os.environ["ROLE"]=="objects":
    client("s3").create_bucket(Bucket="lab-products")
elif os.environ["ROLE"]=="dynamo":
    d=client("dynamodb")
    if "shipments" not in d.list_tables()["TableNames"]:
        d.create_table(TableName="shipments",BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[dict(AttributeName=k,AttributeType="S") for k in ("id","sk","owner")],
            KeySchema=[dict(AttributeName="id",KeyType="HASH"),dict(AttributeName="sk",KeyType="RANGE")],
            GlobalSecondaryIndexes=[dict(IndexName="by_owner",KeySchema=[dict(AttributeName="owner",KeyType="HASH"),dict(AttributeName="id",KeyType="RANGE")],Projection={"ProjectionType":"ALL"})])
else:
    sns=client("sns")
    sqs=client("sqs")
    topic=sns.create_topic(Name="commerce")["TopicArn"]
    def queue(name,**attrs):
        url=sqs.create_queue(QueueName=name,Attributes=attrs)["QueueUrl"]
        return sqs.get_queue_attributes(QueueUrl=url,AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
    for name,events in {
        "inventory":["OrderCreated","PaymentSucceeded","PaymentFailed"],
        "payment":["StockHeld"],
        "order":["StockRejected","StockReleased","StockCommitted","ShippingRegistered","ShippingStarted"],
        "shipping":["OrderConfirmed"],
        "search":["ProductUpdated"]
    }.items():
        dlq=queue(name+"-dlq")
        arn=queue(name,VisibilityTimeout="8",RedrivePolicy=json.dumps({"deadLetterTargetArn":dlq,"maxReceiveCount":"5"}))
        sns.subscribe(TopicArn=topic,Protocol="sqs",Endpoint=arn,Attributes={"RawMessageDelivery":"true","FilterPolicy":json.dumps({"event":events})})
PY
touch /tmp/lab-ready
