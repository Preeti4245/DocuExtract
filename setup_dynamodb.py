"""
Script to create DynamoDB tables for DocuExtract
Run this once to set up the database tables
"""

import boto3
import os

# Configure AWS
dynamodb = boto3.client('dynamodb', region_name=os.getenv('AWS_REGION', 'us-east-1'))

# Create Users Table
try:
    dynamodb.create_table(
        TableName='DocuExtract_Users',
        KeySchema=[
            {'AttributeName': 'user_id', 'KeyType': 'HASH'}
        ],
        AttributeDefinitions=[
            {'AttributeName': 'user_id', 'AttributeType': 'S'},
            {'AttributeName': 'email', 'AttributeType': 'S'}
        ],
        GlobalSecondaryIndexes=[
            {
                'IndexName': 'email-index',
                'KeySchema': [
                    {'AttributeName': 'email', 'KeyType': 'HASH'}
                ],
                'Projection': {'ProjectionType': 'ALL'},
                'ProvisionedThroughput': {
                    'ReadCapacityUnits': 5,
                    'WriteCapacityUnits': 5
                }
            }
        ],
        BillingMode='PAY_PER_REQUEST'
    )
    print("✅ Created DocuExtract_Users table")
except dynamodb.exceptions.ResourceInUseException:
    print("⚠️  DocuExtract_Users table already exists")
except Exception as e:
    print(f"❌ Error creating Users table: {e}")

# Create Documents Table
try:
    dynamodb.create_table(
        TableName='DocuExtract_Documents',
        KeySchema=[
            {'AttributeName': 'document_id', 'KeyType': 'HASH'}
        ],
        AttributeDefinitions=[
            {'AttributeName': 'document_id', 'AttributeType': 'S'},
            {'AttributeName': 'user_id', 'AttributeType': 'S'}
        ],
        GlobalSecondaryIndexes=[
            {
                'IndexName': 'user_id-index',
                'KeySchema': [
                    {'AttributeName': 'user_id', 'KeyType': 'HASH'}
                ],
                'Projection': {'ProjectionType': 'ALL'},
                'ProvisionedThroughput': {
                    'ReadCapacityUnits': 5,
                    'WriteCapacityUnits': 5
                }
            }
        ],
        BillingMode='PAY_PER_REQUEST'
    )
    print("✅ Created DocuExtract_Documents table")
except dynamodb.exceptions.ResourceInUseException:
    print("⚠️  DocuExtract_Documents table already exists")
except Exception as e:
    print(f"❌ Error creating Documents table: {e}")

# Create Extractions Table
try:
    dynamodb.create_table(
        TableName='DocuExtract_Extractions',
        KeySchema=[
            {'AttributeName': 'extraction_id', 'KeyType': 'HASH'}
        ],
        AttributeDefinitions=[
            {'AttributeName': 'extraction_id', 'AttributeType': 'S'},
            {'AttributeName': 'document_id', 'AttributeType': 'S'}
        ],
        GlobalSecondaryIndexes=[
            {
                'IndexName': 'document_id-index',
                'KeySchema': [
                    {'AttributeName': 'document_id', 'KeyType': 'HASH'}
                ],
                'Projection': {'ProjectionType': 'ALL'},
                'ProvisionedThroughput': {
                    'ReadCapacityUnits': 5,
                    'WriteCapacityUnits': 5
                }
            }
        ],
        BillingMode='PAY_PER_REQUEST'
    )
    print("✅ Created DocuExtract_Extractions table")
except dynamodb.exceptions.ResourceInUseException:
    print("⚠️  DocuExtract_Extractions table already exists")
except Exception as e:
    print(f"❌ Error creating Extractions table: {e}")

print("\n✅ DynamoDB setup complete!")
