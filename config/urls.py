"""
URL configuration for config project.
"""
from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from django.urls import include
from crm import views
from declarations import views as decl_views
from messaging import views as messaging_views

urlpatterns = [
    path('admin/', admin.site.urls),

    # Главные страницы
    path('', views.dashboard, name='dashboard'),
    path('deals/', views.deals_view, name='deals'),
    path('api/deal/update-stage/', views.update_deal_stage, name='update_deal_stage'),
    path('analytics/deals/', views.analytics_deals, name='analytics_deals'),

    # Сделки
    path('deal/create/', views.deal_create, name='deal_create'),
    path('deal/<int:deal_id>/edit/', views.deal_edit, name='deal_edit'),
    path('deal/<int:deal_id>/contract/', views.contract_generate, name='contract_generate'),
    path('deal/<int:deal_id>/', views.deal_detail, name='deal_detail'),
    path('api/toggle-checklist/', views.toggle_checklist_item, name='toggle_checklist_item'),
    path('deal/<int:deal_id>/close/', views.deal_close, name='deal_close'),
    path('deal/<int:deal_id>/switch-checklist/<str:op_type>/', views.switch_checklist_type, name='switch_checklist_type'),
    path('api/deal/<int:deal_id>/update-result-code/', views.update_result_code, name='update_result_code'),
    path('deal/<int:deal_id>/purchase/add/', views.purchase_add, name='purchase_add'),
    path('purchase/<int:purchase_id>/delete/', views.purchase_delete, name='purchase_delete'),
    path('purchase/<int:purchase_id>/upload/', views.purchase_upload_doc, name='purchase_upload_doc'),
    path('purchase/doc/<int:doc_id>/delete/', views.purchase_doc_delete, name='purchase_doc_delete'),
    path('suppliers/', views.supplier_list, name='supplier_list'),
    path('suppliers/create/', views.supplier_create, name='supplier_create'),
    path('api/deal/<int:deal_id>/update-amount/', views.update_deal_amount, name='update_deal_amount'),

    # Компании
    path('company/create/', views.company_create, name='company_create'),
    path('company/<int:company_id>/edit/', views.company_edit, name='company_edit'),
    path('company/<int:company_id>/', views.company_detail, name='company_detail'),

    # Профиль
    path('profile/', views.profile_settings, name='profile_settings'),

    # API
    path('api/company/dadata/', views.api_get_company, name='api_company_dadata'),
    path('api/update_stage/', views.update_deal_stage, name='update_stage'),
    path('api/toggle_task/', views.toggle_task, name='toggle_task'),
    path('api/toggle-payment/', views.toggle_payment, name='toggle_payment'),
    path('api/chat-history/', views.get_chat_history, name='get_chat_history'),
    path('api/transcribe/<int:message_id>/', views.transcribe_message, name='transcribe_message'),
    path('api/message/<int:message_id>/no-reply-needed/', views.toggle_no_reply_needed, name='toggle_no_reply_needed'),
    path('api/messages/bulk-no-reply-needed/', views.bulk_no_reply_needed, name='bulk_no_reply_needed'),
    path('api/send-message/<int:channel_id>/', views.send_message_view, name='send_message'),
    path('api/fetch-email/<int:channel_id>/', views.fetch_emails, name='fetch_emails'),

    # Журнал и реестр
    path('work-log/', views.work_log, name='work_log'),
    path('registry/', views.deal_registry, name='deal_registry'),
    path('registry/link/add/', views.deal_link_edit, name='deal_link_edit'),
    path('registry/link/<int:link_id>/edit/', views.deal_link_edit, name='deal_link_edit'),
    path('registry/link/<int:link_id>/delete/', views.deal_link_delete, name='deal_link_delete'),
    path('deal/<int:deal_id>/link/add/', views.deal_link_edit, name='deal_link_add'),
    
    # Управление реестром договоров (добавление и редактирование вручную)
    path('registry/contract/add/', views.contract_registry_edit, name='contract_registry_edit'),
    path('registry/contract/<int:contract_id>/edit/', views.contract_registry_edit, name='contract_registry_edit'),
    path('registry/contract/<int:contract_id>/delete/', views.contract_registry_delete, name='contract_registry_delete'),
    path('registry/invoice/add/', views.invoice_registry_edit, name='invoice_registry_edit'),
    path('registry/invoice/<int:invoice_id>/edit/', views.invoice_registry_edit, name='invoice_registry_edit'),
    path('registry/closing/add/', views.closing_doc_registry_edit, name='closing_doc_registry_edit'),
    path('registry/closing/<int:doc_id>/edit/', views.closing_doc_registry_edit, name='closing_doc_registry_edit'),
    path('deal/<int:deal_id>/add-invoice/', views.deal_add_invoice, name='deal_add_invoice'),
    path('deal/<int:deal_id>/payment-calculator/', views.deal_payment_calculator, name='deal_payment_calculator'),
    path('deal/<int:deal_id>/payment-calculator/save/', views.deal_payment_calculator_save, name='deal_payment_calculator_save'),
    path('deal/<int:deal_id>/payment-calculator/data/', views.deal_payment_calculator_data, name='deal_payment_calculator_data'),
    path('deal/<int:deal_id>/payment-calculator/import/', views.deal_payment_calculator_import, name='deal_payment_calculator_import'),
    path('api/calc/tnved-suggest/', views.api_calc_tnved_suggest, name='api_calc_tnved_suggest'),
    path('api/calc/currency-rate/', views.api_calc_currency_rate, name='api_calc_currency_rate'),
    path('registry/invoice/<int:invoice_id>/delete/', views.invoice_registry_delete, name='invoice_registry_delete'),
    path('registry/invoice/<int:invoice_id>/print/', views.print_invoice, name='print_invoice'),

    # Мессенджеры
    path('messages/', views.messages_inbox, name='messages_inbox'),
    path('webhook/telegram/<int:channel_id>/', views.telegram_webhook, name='telegram_webhook'),
    path('webhook/wazzup/', views.wazzup_webhook, name='wazzup_webhook'),
    path('chats/', messaging_views.internal_chats, name='internal_chats'),
    path('chats/start/<int:user_id>/', messaging_views.start_direct_chat, name='start_direct_chat'),
    path('chats/<int:chat_id>/send/', messaging_views.send_internal_message, name='send_internal_message'),
    path('chats/<int:chat_id>/mark-read/', messaging_views.mark_chat_read, name='mark_chat_read'),
    path('chats/<int:chat_id>/get-messages/', messaging_views.get_new_messages, name='get_new_messages'),
    path('api/unread-count/', messaging_views.get_unread_count, name='get_unread_count'),
    path('chats/message/<int:message_id>/delete/', messaging_views.delete_internal_message, name='delete_internal_message'),
    path('chats/<int:chat_id>/clear/', messaging_views.clear_internal_chat, name='clear_internal_chat'),
    path('messages/unassigned/', views.unassigned_messages, name='unassigned_messages'),
    path('messages/<int:message_id>/assign/', views.assign_message_to_deal, name='assign_message_to_deal'),
    path('messages/<int:message_id>/create-deal/', views.create_deal_from_message, name='create_deal_from_message'),
    path('messages/<int:message_id>/delete/', views.delete_message, name='delete_message'),
    path('deal/<int:deal_id>/send-message/', views.send_message_from_deal, name='send_message_from_deal'),
    path('messages/<int:message_id>/reject/', views.reject_message, name='reject_message'),
    path('api/deals/search/', views.api_deals_search, name='api_deals_search'),

    # Зарплата
    path('my-salary/', views.my_salary, name='my_salary'),
    path('payroll/', views.payroll, name='payroll'),
    path('payroll/<int:user_id>/edit/', views.payroll_edit, name='payroll_edit'),
    path('payroll/auto-calculate/', views.payroll_auto_calculate, name='payroll_auto_calculate'),

    # Комиссии (правила)
    path('commissions/', views.commission_rules, name='commission_rules'),
    path('commissions/<int:rule_id>/delete/', views.commission_rule_delete, name='commission_rule_delete'),

    # Воронки / этапы
    path('stages/', views.stage_list, name='stage_list'),
    path('deal/<int:deal_id>/update-dt/', views.deal_update_dt, name='deal_update_dt'),
    path('api/advance-stage/', views.api_advance_stage, name='api_advance_stage'),

    # Авторизация
    path('login/', auth_views.LoginView.as_view(template_name='crm/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    # Печать
    path('deal/<int:deal_id>/print/', views.print_choose, name='print_choose'),
    path('deal/<int:deal_id>/print/<str:doc_type>/', views.print_generate, name='print_generate'),

    # Задачи
    path('my-tasks/', views.my_tasks, name='my_tasks'),
    path('task/<int:task_id>/postpone/', views.task_postpone, name='task_postpone'),
    path('task/<int:task_id>/edit/', views.task_edit, name='task_edit'),
    path('projects/', views.projects_list, name='projects_list'),
    path('project/create/', views.project_create, name='project_create'),
    path('project/<int:project_id>/', views.project_detail, name='project_detail'),
    path('project/<int:project_id>/edit/', views.project_edit, name='project_edit'),

    # Кадры (HR)
    path('hr/', views.hr_management, name='hr_management'),
    path('hr/position/add/', views.position_edit, name='position_edit'),
    path('hr/position/<int:position_id>/edit/', views.position_edit, name='position_edit'),
    path('hr/penalty/add/', views.penalty_edit, name='penalty_edit'),
    path('hr/penalty/<int:penalty_id>/edit/', views.penalty_edit, name='penalty_edit'),
    path('hr/assign/<int:user_id>/', views.assign_position, name='assign_position'),
    path('hr/instruction/<int:emp_pos_id>/', views.view_instruction, name='view_instruction'),
    path('hr/remove-position/<int:emp_pos_id>/', views.remove_position, name='remove_position'),
    path('profile/add-child/', views.add_child, name='add_child'),
    path('profile/delete-child/<int:child_id>/', views.delete_child, name='delete_child'),
    path('company-map/', views.company_map, name='company_map'),
    path('hr/employee/create/', views.hr_create_employee, name='hr_create_employee'),

    # Настройки КТС, на какую стоимость не реагировать
    path('settings/global/', views.global_settings, name='global_settings'),

    # Справочник и Чек-листы
    path('reference/', views.reference_list, name='reference_list'),
    path('reference/<int:article_id>/', views.reference_detail, name='reference_detail'),
    path('checklist/start/<str:section_code>/', views.checklist_start, name='checklist_start'),
    path('checklist/view/<str:section_code>/', views.checklist_view, name='checklist_view'),
    path('deal/<int:deal_id>/check/<str:question_id>/', views.declaration_check_step, name='declaration_check_step'),
    path('deal/<int:deal_id>/check-declaration/', views.declaration_check_start, name='declaration_check_start'),
    path('report/check/<int:report_id>/', views.declaration_check_view, name='declaration_check_view'),
    path('check-reports/', views.check_reports_log, name='check_reports_log'),
    path('api/update-checklist-item/', views.update_checklist_item, name='update_checklist_item'),
    path('deal/<int:deal_id>/add-checklist-item/', views.add_checklist_item, name='add_checklist_item'),
    path('deal/<int:deal_id>/export-checklist/', views.export_checklist_excel, name='export_checklist_excel'),
    path('deal/<int:deal_id>/import-checklist/', views.import_checklist_excel, name='import_checklist_excel'),
    path('checklist-item/<int:item_id>/upload/', views.upload_doc_to_checklist, name='upload_doc_to_checklist'),
    path('checklist-item/<int:item_id>/missing/', views.mark_doc_missing, name='mark_doc_missing'),
    path('document/<int:doc_id>/delete/', views.delete_document, name='delete_document'),
    path('document/<int:doc_id>/view/', views.view_document, name='view_document'),
    path('document/<int:doc_id>/download/', views.download_document, name='download_document'),
    path('document/<int:doc_id>/sync-disk/', views.sync_document_to_disk, name='sync_document_to_disk'),
    path('api/message/<int:message_id>/add-attachment/', views.add_attachment_to_checklist, name='add_attachment_to_checklist'),

    # Тестирование
    path('quiz/', views.quiz_start, name='quiz_start'),
    path('quiz/begin/<int:category_id>/', views.quiz_begin, name='quiz_begin'),
    path('quiz/view/', views.quiz_view, name='quiz_view'),
    path('quiz/finish/', views.quiz_finish, name='quiz_finish'),


    # Результаты
    path('my-quiz-results/', views.my_quiz_results, name='my_quiz_results'),
    path('all-quiz-results/', views.all_quiz_results, name='all_quiz_results'),

    # Поисковик
    path('search/', views.global_search, name='global_search'),

    # Декларация
    path('settings/declaration-layout/', views.declaration_layout_settings, name='declaration_layout_settings'),
    path('settings/declaration-explanations/', views.declaration_graph_explanations_settings, name='declaration_graph_explanations_settings'),
    path('api/declaration-explanations/<str:graph_code>/', views.declaration_graph_explanation_api, name='declaration_graph_explanation_api'),
    path('api/declaration-explanations/attachments/<int:attachment_id>/delete/', views.declaration_graph_explanation_attachment_delete, name='declaration_graph_explanation_attachment_delete'),
    path('declarations/', views.declaration_list, name='declaration_list'),
    path('declarations/create/', views.declaration_create, name='declaration_create'),
    path('declarations/create/<int:deal_id>/', views.declaration_create, name='declaration_create_for_deal'),
    path('declarations/<int:declaration_id>/', views.declaration_detail, name='declaration_detail'),
    path('declarations/<int:declaration_id>/transfer/', views.declaration_transfer, name='declaration_transfer'),
    path('declarations/<int:declaration_id>/delete/', views.declaration_delete, name='declaration_delete'),
    path('declarations/<int:declaration_id>/export/', decl_views.declaration_export, name='declaration_export'),
    path('declarations/import/', decl_views.declaration_import, name='declaration_import'),
    path('api/declarations/import/', decl_views.declaration_import_ajax, name='declaration_import_ajax'),
    path('api/declarations/currency-rate/', decl_views.api_currency_rate, name='api_currency_rate'),
    path('api/declarations/tnved/', decl_views.api_tnved, name='api_tnved'),
    path('declarations/<int:declaration_id>/item/add/', views.declaration_item_edit, name='declaration_item_add'),
    path('declarations/<int:declaration_id>/item/<int:item_id>/edit/', views.declaration_item_edit, name='declaration_item_edit'),
    path('api/declarations/<int:declaration_id>/item/<int:item_id>/field/', views.declaration_item_field_update, name='api_declaration_item_field'),
    path('api/declarations/<int:declaration_id>/items/reorder/', views.api_declaration_items_reorder, name='api_declaration_items_reorder'),
    path('api/declarations/<int:declaration_id>/check/', decl_views.api_declaration_check, name='api_declaration_check'),
    path('declarations/<int:declaration_id>/item/<int:item_id>/delete/', views.declaration_item_delete, name='declaration_item_delete'),
    path('api/company/<int:company_id>/details/', views.api_company_details, name='api_company_details'),

    # Документы декларации (графа 44)
    path('declarations/<int:declaration_id>/documents/', views.declaration_documents, name='declaration_documents'),
    path('declarations/<int:declaration_id>/documents/add/', views.declaration_documents, name='declaration_document_add'),
    path('declarations/<int:declaration_id>/documents/<int:doc_id>/edit/', views.declaration_document_edit, name='declaration_document_edit'),
    path('declarations/<int:declaration_id>/documents/<int:doc_id>/delete/', views.declaration_document_delete, name='declaration_document_delete'),
    path('declarations/<int:declaration_id>/graphs/<str:graph_code>/attachments/', views.declaration_graph_attachments, name='declaration_graph_attachments'),
    path('declarations/<int:declaration_id>/graphs/attachments/<int:attachment_id>/delete/', views.declaration_graph_attachment_delete, name='declaration_graph_attachment_delete'),
    path('declarations/blank-scale/', views.declaration_blank_scale_save, name='declaration_blank_scale_save'),

    # Информационно-правовая база (НПА, редакции, меры, комментарии)
    path('legal/', include('legal.urls')),

    # Добавление КТС, если ДТ выпустили в 12 статусе
    path('deal/<int:deal_id>/kts-check/', views.deal_kts_check, name='deal_kts_check'),

    # OCR распознавание текста и скачивание в ворд
    path('document/<int:doc_id>/recognize/', views.recognize_document, name='recognize_document'),
    path('document/<int:doc_id>/download-word/', views.download_word, name='download_word'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)