from kafka.admin import KafkaAdminClient, NewPartitions, NewTopic
from kafka.errors import TopicAlreadyExistsError

from hoshimi.config import Settings


def ensure_topic(settings: Settings) -> None:
    admin = KafkaAdminClient(
        bootstrap_servers=settings.kafka_bootstrap.split(","),
        client_id="hoshimi-admin",
    )
    try:
        _ensure_one(admin, settings.kafka_topic, settings.kafka_partitions)
        _ensure_one(admin, f"{settings.kafka_topic}.dlq", settings.kafka_partitions)
    finally:
        admin.close()


def _ensure_one(admin: KafkaAdminClient, name: str, partitions: int) -> None:
    try:
        admin.create_topics([NewTopic(name=name, num_partitions=partitions, replication_factor=1)])
    except TopicAlreadyExistsError:
        described = admin.describe_topics([name])
        current = len(described[0]["partitions"])
        if current < partitions:
            admin.create_partitions({name: NewPartitions(total_count=partitions)})
