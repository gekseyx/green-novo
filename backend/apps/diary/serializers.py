from rest_framework import serializers

from .models import CareType, DiaryEntry, DiaryPhoto, Fertilizer, Phenophase, Recommendation


# build: K7D4B7


class CareTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CareType
        fields = ['id', 'name']


class FertilizerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fertilizer
        fields = ['id', 'name']


class PhenophaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Phenophase
        fields = ['id', 'name']


class DiaryPhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = DiaryPhoto
        fields = ['id', 'file_key', 'preview_key', 'sort_order', 'deleted_at', 'deletion_reason']
        read_only_fields = ['id', 'deleted_at', 'deletion_reason']


class RecommendationSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(source='teacher.get_full_name', read_only=True)

    class Meta:
        model = Recommendation
        fields = ['id', 'teacher', 'teacher_name', 'entry', 'plant', 'text', 'created_at']
        read_only_fields = ['id', 'teacher', 'entry', 'plant', 'created_at']


class DiaryEntrySerializer(serializers.ModelSerializer):
    # Вложенный вывод фотографий и рекомендаций
    photos = DiaryPhotoSerializer(many=True, required=False)
    recommendations = RecommendationSerializer(many=True, read_only=True)

    # Удобные для фронтенда названия связанных объектов
    plant_name = serializers.CharField(source='plant.name', read_only=True)
    fertilizer_name = serializers.CharField(source='fertilizer.name', read_only=True)

    class Meta:
        model = DiaryEntry
        fields = [
            'id', 'plant', 'plant_name', 'author_student', 'entry_kind',
            'care_type', 'fertilizer', 'fertilizer_name', 'phenophase',
            'event_date', 'height_cm', 'age_months', 'comment',
            'has_problem', 'problem_type', 'archived_at',
            'created_at', 'updated_at', 'photos', 'recommendations'
        ]
        read_only_fields = ['id', 'author_student', 'archived_at', 'created_at', 'updated_at']

    def create(self, validated_data):
        # Вытаскиваем фото из запроса, чтобы сохранить их отдельно
        photos_data = validated_data.pop('photos', [])
        entry = DiaryEntry.objects.create(**validated_data)

        # Создаем привязанные фотографии
        for photo_data in photos_data:
            DiaryPhoto.objects.create(entry=entry, **photo_data)
        return entry

    def validate(self, data):
        # Бизнес-правила из 02-data-model.md и 04-internals.md
        entry_kind = data.get('entry_kind')

        # Проверка: для ухода обязателен тип ухода
        if entry_kind == 'care' and not data.get('care_type'):
            raise serializers.ValidationError(
                {"care_type": "Для записи об уходе необходимо указать тип ухода."}
            )

        # Проверка: для смены фенофазы обязательно указание фенофазы
        if entry_kind == 'phenophase' and not data.get('phenophase'):
            raise serializers.ValidationError(
                {"phenophase": "Для смены фенофазы необходимо указать фенофазу."}
            )

        # Проверка: для ухода обязательно прикрепить хотя бы одно фото
        photos = data.get('photos', [])
        if entry_kind == 'care' and not photos:
            raise serializers.ValidationError(
                {"photos": "Для записи об уходе необходимо прикрепить хотя бы одно фото."}
            )

        return data


class DiaryEntryListSerializer(serializers.ModelSerializer):
    """Облегченный сериализатор для ленты (чтобы не грузить лишнее)."""
    plant_name = serializers.CharField(source='plant.name', read_only=True)
    fertilizer_name = serializers.CharField(source='fertilizer.name', read_only=True)
    recommendations = RecommendationSerializer(many=True, read_only=True)
    photos = DiaryPhotoSerializer(many=True, read_only=True)

    class Meta:
        model = DiaryEntry
        fields = [
            'id', 'plant', 'plant_name', 'entry_kind', 'event_date',
            'comment', 'has_problem', 'problem_type', 'height_cm',
            'fertilizer_name', 'recommendations', 'photos'
        ]