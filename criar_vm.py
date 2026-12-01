"""Tenta criar a VM Always Free 'gira-server' na Oracle Cloud (Sao Paulo).

Regras pra nunca sair do gratis:
- Shape VM.Standard.A1.Flex com 2 OCPU / 12 GB (teto Always Free).
- So cria se nao existir nenhuma instancia A1 ativa na conta.
- Usa a rede ja existente (VCN + subnet publica criadas antes).
"""
import os
import sys

import oci

NOME = "gira-server"
SHAPE = "VM.Standard.A1.Flex"
OCPUS = 2
MEMORIA_GB = 12
ESTADOS_ATIVOS = {"PROVISIONING", "STARTING", "RUNNING", "STOPPING", "STOPPED"}


def saida(chave, valor):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            f.write(f"{chave}={valor}\n")


def main():
    config = {
        "user": os.environ["OCI_USER"],
        "tenancy": os.environ["OCI_TENANCY"],
        "fingerprint": os.environ["OCI_FINGERPRINT"],
        "key_content": os.environ["OCI_KEY"],
        "region": os.environ.get("OCI_REGION", "sa-saopaulo-1"),
    }
    oci.config.validate_config(config)
    tenancy = config["tenancy"]

    compute = oci.core.ComputeClient(config)
    rede = oci.core.VirtualNetworkClient(config)
    iam = oci.identity.IdentityClient(config)

    # 1. Ja existe? Entao nao cria outra (protege o limite gratis).
    instancias = oci.pagination.list_call_get_all_results(
        compute.list_instances, compartment_id=tenancy
    ).data
    a1_ativas = [i for i in instancias if i.shape == SHAPE and i.lifecycle_state in ESTADOS_ATIVOS]
    if a1_ativas:
        for i in a1_ativas:
            print(f"Ja existe: {i.display_name} ({i.lifecycle_state}) {i.id}")
        saida("criada", "sim")
        return 0

    # 2. Descobre AD, subnet publica e imagem Ubuntu 24.04 ARM.
    ad = iam.list_availability_domains(tenancy).data[0].name
    subnets = [
        s for s in rede.list_subnets(tenancy).data
        if s.lifecycle_state == "AVAILABLE" and not s.prohibit_public_ip_on_vnic
    ]
    if not subnets:
        print("ERRO: nenhuma subnet publica encontrada.")
        return 1
    subnet = subnets[0]
    imagens = compute.list_images(
        tenancy,
        operating_system="Canonical Ubuntu",
        operating_system_version="24.04",
        shape=SHAPE,
        sort_by="TIMECREATED",
        sort_order="DESC",
    ).data
    imagens = [i for i in imagens if "Minimal" not in i.display_name] or imagens
    imagem = imagens[0]
    print(f"AD={ad} subnet={subnet.display_name} imagem={imagem.display_name}")

    # 3. Tenta criar.
    detalhes = oci.core.models.LaunchInstanceDetails(
        compartment_id=tenancy,
        availability_domain=ad,
        display_name=NOME,
        shape=SHAPE,
        shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
            ocpus=OCPUS, memory_in_gbs=MEMORIA_GB
        ),
        source_details=oci.core.models.InstanceSourceViaImageDetails(image_id=imagem.id),
        create_vnic_details=oci.core.models.CreateVnicDetails(
            subnet_id=subnet.id, assign_public_ip=True
        ),
        metadata={"ssh_authorized_keys": os.environ["SSH_PUB"].strip()},
    )
    try:
        resp = compute.launch_instance(detalhes, retry_strategy=oci.retry.NoneRetryStrategy())
    except oci.exceptions.ServiceError as e:
        print(f"Sem sucesso ({e.status} {e.code}): {e.message}")
        saida("criada", "nao")
        # Falta de vaga e limite de requisicoes sao esperados: nao marca o job como erro.
        if e.status in (429, 500) or "capacity" in str(e.message).lower():
            return 0
        return 1

    print(f"CRIADA! {resp.data.display_name} {resp.data.id} estado={resp.data.lifecycle_state}")
    saida("criada", "sim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
