from django.contrib import admin

from .models import (
    LegalDocument, DocumentVersion, DocumentFragment, Amendment,
    DocumentRelation, LegalNote, TradeMeasure,
)


class DocumentVersionInline(admin.TabularInline):
    model = DocumentVersion
    fk_name = 'document'
    extra = 0
    fields = ('version_no', 'valid_from', 'valid_to', 'is_current', 'amendment_document', 'original_file')


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = ('id', 'doc_type', 'number', 'date_signed', 'issuer', 'status', 'jurisdiction', 'title')
    list_filter = ('doc_type', 'status', 'jurisdiction', 'issuer')
    search_fields = ('number', 'title', 'issuer', 'official_url')
    inlines = [DocumentVersionInline]


class DocumentFragmentInline(admin.TabularInline):
    model = DocumentFragment
    extra = 0
    fields = ('sort_order', 'level', 'number', 'path', 'title')
    show_change_link = True


@admin.register(DocumentVersion)
class DocumentVersionAdmin(admin.ModelAdmin):
    list_display = ('id', 'document', 'version_no', 'valid_from', 'valid_to', 'is_current')
    list_filter = ('is_current',)
    search_fields = ('document__number', 'document__title', 'note')
    inlines = [DocumentFragmentInline]


@admin.register(DocumentFragment)
class DocumentFragmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'version', 'level', 'number', 'path')
    list_filter = ('level',)
    search_fields = ('path', 'number', 'title', 'text_plain')
    readonly_fields = ('search_vector',)


@admin.register(LegalNote)
class LegalNoteAdmin(admin.ModelAdmin):
    list_display = ('id', 'note_type', 'document', 'fragment', 'author', 'visibility', 'needs_review', 'created_at')
    list_filter = ('note_type', 'visibility', 'needs_review')
    search_fields = ('body', 'document__number', 'document__title')


@admin.register(TradeMeasure)
class TradeMeasureAdmin(admin.ModelAdmin):
    list_display = ('id', 'measure_type', 'hs_from', 'hs_to', 'country_code',
                    'direction', 'required_doc', 'valid_from', 'valid_to')
    list_filter = ('measure_type', 'direction', 'country_code')
    search_fields = ('hs_from', 'hs_to', 'required_doc', 'condition', 'legal_basis__number', 'legal_basis__title')


@admin.register(Amendment)
class AmendmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'target_document', 'changer_document', 'change_type', 'effective_date')
    list_filter = ('change_type',)
    search_fields = ('target_document__number', 'changer_document__number', 'summary')


@admin.register(DocumentRelation)
class DocumentRelationAdmin(admin.ModelAdmin):
    list_display = ('id', 'from_fragment', 'relation_type', 'to_document', 'to_fragment')
    list_filter = ('relation_type',)
    search_fields = ('to_document__number', 'to_document__title')
