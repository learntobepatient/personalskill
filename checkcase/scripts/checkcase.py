import os
import xml.etree.ElementTree as ET
from pathlib import Path
import argparse
import datetime
import time
import paramiko


def parse_xml_files(directory_path):
    """
    解析指定目录下的所有output.xml文件，检测测试失败情况

    Args:
        directory_path (str): 要搜索的目录路径

    Returns:
        list: 包含每个xml文件所在文件夹名和检测结果的字典列表
    """
    results = []

    # 遍历目录树查找所有output.xml文件
    for root, dirs, files in os.walk(directory_path):
        for file in files:
            if file == "output.xml":
                file_path = os.path.join(root, file)
                folder_name = os.path.basename(root)

                try:
                    # 解析XML文件
                    tree = ET.parse(file_path)
                    root_element = tree.getroot()

                    # 查找统计信息
                    statistics = root_element.find('.//statistics/total/stat')

                    if statistics is not None:
                        # 获取测试结果属性
                        pass_count = int(statistics.get('pass', 0))
                        fail_count = int(statistics.get('fail', 0))
                        skip_count = int(statistics.get('skip', 0))

                        has_error = fail_count > 0
                        details = f"pass: {pass_count}, fail: {fail_count}, skip: {skip_count}"

                        results.append({
                            'folder': folder_name,
                            'has_error': has_error,
                            'details': details
                        })
                    else:
                        # 如果没有找到统计信息，检查是否有其他错误指示
                        errors = root_element.findall('.//error')
                        if errors:
                            results.append({
                                'folder': folder_name,
                                'has_error': True,
                                'details': f"Found {len(errors)} error elements"
                            })
                        else:
                            results.append({
                                'folder': folder_name,
                                'has_error': False,
                                'details': "No statistics found but no obvious errors"
                            })

                except ET.ParseError as e:
                    # XML解析错误
                    results.append({
                        'folder': folder_name,
                        'has_error': True,
                        'details': f"XML Parse Error: {str(e)}"
                    })
                except Exception as e:
                    # 其他错误
                    results.append({
                        'folder': folder_name,
                        'has_error': True,
                        'details': f"Error: {str(e)}"
                    })

    return results


def generate_mkdir_command(path, include_files=True, include_folders=True, exclude_hidden=True):
    """
    生成指定路径下文件和文件夹的mkdir命令

    参数:
    path - 要扫描的路径
    include_files - 是否包含文件
    include_folders - 是否包含文件夹
    exclude_hidden - 是否排除隐藏文件/文件夹(以.开头的)
    """
    try:
        # 获取指定路径下的所有文件和文件夹名称
        items = os.listdir(path)

        selected_items = []

        for item in items:
            # 排除隐藏文件/文件夹（如果需要）
            if exclude_hidden and item.startswith('.'):
                continue

            item_path = os.path.join(path, item)
            is_file = os.path.isfile(item_path)
            is_dir = os.path.isdir(item_path)

            # 根据参数选择要包含的项目
            if (is_file and include_files) or (is_dir and include_folders):
                selected_items.append(f'"{item}"')

        return "mkdir " + " ".join(selected_items)

    except FileNotFoundError:
        return f"错误: 路径 '{path}' 不存在"
    except PermissionError:
        return f"错误: 没有权限访问路径 '{path}'"
    except Exception as e:
        return f"错误: {str(e)}"


def delete_files_with_extension(path, extension):
    """
    删除指定路径下所有带有指定后缀的文件

    参数:
    path (str): 要搜索的目录路径
    extension (str): 要删除的文件后缀（例如: '.txt', '.log'）
    """
    # 确保扩展名以点开头
    if not extension.startswith('.'):
        extension = '.' + extension

    # 检查路径是否存在
    if not os.path.exists(path):
        print(f"错误: 路径 '{path}' 不存在")
        return

    # 遍历目录
    deleted_count = 0
    for root, dirs, files in os.walk(path):
        for file in files:
            if file.endswith(extension):
                file_path = os.path.join(root, file)
                try:
                    os.remove(file_path)
                    print(f"已删除: {file_path}")
                    deleted_count += 1
                except Exception as e:
                    print(f"删除文件失败 {file_path}: {e}")

    print(f"操作完成。共删除了 {deleted_count} 个文件。")


def sftp_upload_file(local_path, project_name):
    """
    通过SFTP上传文件到远程服务器

    Args:
        local_path: 本地文件夹路径
        project_name: 项目名称
    """

    # 主机连接信息
    hostname = '10.20.50.1'
    port = 22
    username = '0027025174/172.16.24.158/zoms'
    password = 'RZCtm@202512'

    # 获取当前时间（格式：20250106）
    current_time = datetime.datetime.now().strftime('%Y%m%d')

    # 构建远程基础路径
    remote_base_path = f'/home/zoms/daily_check_case/{project_name}/{current_time}/rzc/'

    try:
        # 创建SSH客户端
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        # 连接服务器
        print(f"正在连接服务器 {hostname}:{port}...")
        ssh.connect(hostname=hostname, port=port,
                    username=username, password=password, timeout=30)

        # 创建SFTP客户端
        sftp = ssh.open_sftp()
        print("SFTP连接成功")

        # 确保远程基础路径存在
        try:
            sftp.stat(remote_base_path)
            print(f"远程基础路径已存在: {remote_base_path}")
        except FileNotFoundError:
            print(f"创建远程基础路径: {remote_base_path}")
            # 递归创建目录
            dir_parts = remote_base_path.strip('/').split('/')
            current_path = ''
            for part in dir_parts:
                current_path += '/' + part
                try:
                    sftp.stat(current_path)
                except FileNotFoundError:
                    sftp.mkdir(current_path)

        # 检查本地路径是否存在
        if not os.path.exists(local_path):
            print(f"错误: 本地路径不存在: {local_path}")
            print(f"当前工作目录: {os.getcwd()}")
            print("请确保:")
            print("1. 路径是正确的")
            print("2. 在Linux环境下使用Linux路径格式")
            print("3. 或者将文件复制到可访问的路径")
            return False, f"本地路径不存在: {local_path}"

        # 获取本地文件夹的最后一个目录名
        # 处理Windows路径格式
        if '\\' in local_path:
            local_folder_name = local_path.split('\\')[-1]
        else:
            local_folder_name = os.path.basename(os.path.normpath(local_path))
        # 确保文件夹名称使用正确的编码
        local_folder_name = local_folder_name.encode('utf-8', errors='ignore').decode('utf-8')
        print(f"本地文件夹名称: {local_folder_name}")

        # 构建远程完整路径
        remote_full_path = os.path.join(remote_base_path, local_folder_name).replace('\\', '/')
        # 确保路径使用正确的编码
        remote_full_path = remote_full_path.encode('utf-8', errors='ignore').decode('utf-8')

        # 在远程创建对应的文件夹
        try:
            sftp.stat(remote_full_path)
            print(f"远程文件夹已存在: {remote_full_path}")
        except FileNotFoundError:
            print(f"创建远程文件夹: {remote_full_path}")
            sftp.mkdir(remote_full_path)

        # 递归遍历本地文件夹，上传所有文件
        uploaded_count = 0
        for root, dirs, files in os.walk(local_path):
            # 计算相对于本地路径的相对路径
            rel_path = os.path.relpath(root, local_path)
            if rel_path == '.':
                rel_path = ''

            for filename in files:
                local_file_path = os.path.join(root, filename)
                # 确保文件名使用正确的编码
                filename = filename.encode('utf-8', errors='ignore').decode('utf-8')

                # 构建远程文件路径
                if rel_path:
                    # 如果文件在子目录中，需要在远程也创建相同的目录结构
                    rel_path = rel_path.encode('utf-8', errors='ignore').decode('utf-8')
                    remote_file_dir = os.path.join(remote_full_path, rel_path).replace('\\', '/')
                    remote_file_path = os.path.join(remote_file_dir, filename).replace('\\', '/')

                    # 确保远程子目录存在
                    remote_file_dir = remote_file_dir.encode('utf-8', errors='ignore').decode('utf-8')
                    try:
                        sftp.stat(remote_file_dir)
                    except FileNotFoundError:
                        print(f"创建远程子目录: {remote_file_dir}")
                        sftp.mkdir(remote_file_dir)
                else:
                    remote_file_path = os.path.join(remote_full_path, filename).replace('\\', '/')

                # 确保远程文件路径使用正确的编码
                remote_file_path = remote_file_path.encode('utf-8', errors='ignore').decode('utf-8')

                # 上传文件
                try:
                    print(f"上传文件: {local_file_path} -> {remote_file_path}")
                    sftp.put(local_file_path, remote_file_path)
                    uploaded_count += 1
                except Exception as e:
                    print(f"上传文件失败 {local_file_path}: {str(e)}")

        # 检查是否有文件上传
        if uploaded_count == 0:
            print(f"警告: 没有找到任何文件上传!")
            print(f"本地路径: {local_path}")
            print(f"请检查路径是否正确或文件夹是否为空")
        else:
            print(f"成功上传 {uploaded_count} 个文件")

        # 关闭连接
        sftp.close()
        ssh.close()
        print("连接已关闭")
        return True, f"文件上传完成，共上传 {uploaded_count} 个文件"

    except Exception as e:
        print(f"上传过程中发生错误: {str(e)}")
        raise


def execute_remote_script(project_name, timeout=100):
    """
    在远程主机上执行脚本

    Args:
        project_name: 项目名称
    """
    # 主机信息
    hostname = '10.20.50.1'
    port = 22
    username = '0027025174/172.16.24.158/zoms'
    password = 'RZCtm@202512'

    # 构造脚本路径
    script_name = f'zcm_checker_{project_name}.py'
    script_dir = f'/home/zoms/daily_check_case/{project_name}/'
    script_path = script_dir + script_name

    try:
        # 创建SSH客户端
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        print(f"正在连接主机 {hostname}:{port}...")
        ssh.connect(hostname, port, username, password)

        # 使用一个完整的shell命令
        command = f"""
        cd "{script_dir}"
        python3 {script_name}
        """

        print(f"执行命令: cd {script_dir} && python3 {script_name}")

        # 创建通道
        transport = ssh.get_transport()
        channel = transport.open_session()

        # 设置终端类型和大小
        channel.get_pty(term='xterm', width=200, height=50)
        channel.setblocking(0)

        # 执行命令
        channel.exec_command(command)

        # 等待并读取输出
        output = ""
        start_time = time.time()

        while True:
            # 检查是否超时
            if time.time() - start_time > timeout:
                print("执行超时")
                break

            # 检查通道是否关闭
            if channel.exit_status_ready():
                print("通道已关闭")
                break

            # 读取输出
            try:
                while channel.recv_ready():
                    data = channel.recv(4096).decode('utf-8', errors='ignore')
                    if data:
                        output += data
                        print(data, end='')

                while channel.recv_stderr_ready():
                    data = channel.recv_stderr(4096).decode('utf-8', errors='ignore')
                    if data:
                        output += data
                        print(f"[ERROR] {data}", end='')
            except:
                pass

            # 检查是否还有数据
            time.sleep(0.1)

        # 获取退出状态
        exit_status = channel.recv_exit_status()

        print(f"\n退出状态: {exit_status}")

        channel.close()
        ssh.close()

        # 解析输出
        if output:
            # 提取关键行
            key_lines = []
            for line in output.split('\n'):
                if '测试用例' in line or '用例数' in line or '用例报告地址' in line:
                    key_lines.append(line.strip())

            key_output = '\n'.join(key_lines)

            if exit_status == 0:
                return True, f"执行成功\n\n完整输出:\n{output}\n\n关键信息:\n{key_output}"
            else:
                return False, f"执行失败，退出码: {exit_status}\n\n输出:\n{output}"
        else:
            return False, "没有获取到任何输出"

    except Exception as e:
        return False, f"连接或执行失败: {str(e)}"


def main(option=None):
    if option=='c':
        # 获取用户输入的目录路径
        directory_path = input("请输入要搜索的目录路径: ").strip()

        # 检查路径是否存在
        if not os.path.exists(directory_path):
            print("错误：指定的路径不存在")
            return

        # 解析XML文件
        results = parse_xml_files(directory_path)

        # 输出结果
        print("\n检测结果:")
        print("-" * 60)
        for result in results:
            status = "报错" if result['has_error'] else "正常"
            print(f"文件夹: {result['folder']}, 状态: {status}, 详情: {result['details']}")

        # 统计信息
        total = len(results)
        errors = sum(1 for r in results if r['has_error'])
        print("\n统计信息:")
        print(f"总共检测: {total} 个文件, 其中报错: {errors} 个")

        # 列出所有报错的文件夹名字
        if errors > 0:
            print("\n报错的文件夹:")
            print("-" * 30)
            error_folders = [r['folder'] for r in results if r['has_error']]
            for folder in error_folders:
                print(f"- {folder}")

    if option=='f':
        directory_path = input("请输入要搜索的目录路径: ").strip()
        # 生成mkdir命令
        command = generate_mkdir_command(directory_path)

        # 输出结果
        print(command)

    if option=='d':
        parser = argparse.ArgumentParser(description='删除指定路径下所有带有指定后缀的文件')
        path = input("请输入要删除的目录路径: ").strip()
        extension = input("请输入要删除的后缀: ").strip()

        # parser.add_argument('path', help='要搜索的目录路径')
        # parser.add_argument('extension', help='要删除的文件后缀（例如: txt, .log）')
        # args = parser.parse_args()

        # 执行删除操作
        delete_files_with_extension(path, extension)

    if option =='u':
        local_file = input("输入本地路径:").strip()
        project = input("\n输入项目名称:").strip()


        print("=" * 60)
        print("开始文件上传")
        print("=" * 60)

        # 上传文件
        success, result = sftp_upload_file(local_file, project)

        if success:
            print("文件上传成功!")

            print("\n" + "=" * 60)
            print("开始执行远程脚本")
            print("=" * 60)

            # 执行远程脚本
            success, result = execute_remote_script(project)

            if success:
                print("脚本执行成功!")
            else:
                print(f"脚本执行失败: {result}")
        else:
            print(f"文件上传失败: {result}")

    if option =='r':
        project = input("输入要检查的项目名称:").strip()

        print("=" * 60)
        print(f"开始执行远程检查脚本 - 项目: {project}")
        print("=" * 60)

        # 执行远程脚本
        success, result = execute_remote_script(project)

        if success:
            print("脚本执行成功!")
        else:
            print(f"脚本执行失败: {result}")


    """
    输入不同的命令来执行不同的功能
    参数:
    d 删除指定文件
    c 检查用例是否正确
    f 获取路径下文件名称
    u 上传文件并执行远程脚本
    r 只执行远程检查脚本（不上传文件）
    """
if __name__ == "__main__":
    option = input("请输入需要执行的命令: ").strip()
    main(option)