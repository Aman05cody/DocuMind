-- Dedicated DocuMind database only; retains Phase 3 owner RLS.
begin;
create index documind_chunks_fts_idx on public.documind_chunks using gin(to_tsvector('english'::regconfig,text));
create function public.documind_candidates(
 p_workspace uuid,p_model text,p_embedding extensions.vector(384),p_terms text,p_strategy text,
 p_k integer default 20,p_documents uuid[] default null,p_mime text default null,p_page integer default null,p_section text default null
)
returns table(chunk_id uuid,document_id uuid,version integer,ordinal integer,block_index integer,char_start integer,char_end integer,
 text text,page_start integer,page_end integer,section_path jsonb,name text,mime text,score double precision)
language sql stable security invoker set search_path='' as $$
 with scoped as (
 select c.*,d.name,d.mime from public.documind_chunks c
 join public.documind_documents d on (d.workspace_id,d.id,d.version)=(c.workspace_id,c.document_id,c.version)
 where c.workspace_id=p_workspace and d.status='ready'
 and (p_documents is null or c.document_id=any(p_documents))
 and (p_mime is null or p_mime=d.mime)
 and (p_page is null or p_page between c.page_start and c.page_end)
 and (p_section is null or exists(select 1 from jsonb_array_elements_text(c.section_path) s where strpos(lower(s),lower(p_section))>0))
 ), ranked as (
 select c.*,1-(e.embedding operator(extensions.<=>) p_embedding) as score from scoped c
 join public.documind_embeddings e on (e.workspace_id,e.document_id,e.version,e.chunk_id)=(c.workspace_id,c.document_id,c.version,c.id)
 where p_strategy='dense' and e.model_key=p_model and p_embedding is not null and extensions.vector_norm(p_embedding)>0
 union all
 select c.*,ts_rank_cd(to_tsvector('english'::regconfig,c.text),websearch_to_tsquery('english'::regconfig,p_terms))::double precision as score
 from scoped c where p_strategy='keyword' and p_terms is not null and p_terms<>''
 and to_tsvector('english'::regconfig,c.text) @@ websearch_to_tsquery('english'::regconfig,p_terms)
 )
 select id,document_id,version,ordinal,block_index,char_start,char_end,text,page_start,page_end,section_path,name,mime,score
 from ranked order by score desc,id limit greatest(1,least(coalesce(p_k,20),60));
$$;
revoke all on function public.documind_candidates(uuid,text,extensions.vector,text,text,integer,uuid[],text,integer,text) from public,anon,authenticated;
grant execute on function public.documind_candidates(uuid,text,extensions.vector,text,text,integer,uuid[],text,integer,text) to authenticated;
commit;
